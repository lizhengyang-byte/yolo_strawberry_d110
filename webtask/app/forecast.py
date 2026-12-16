"""历史数据驱动的机器学习产量预测引擎。

与 `yield_forecast.py`（物候/积温模型，用于视频跟踪的实时"几天后成熟"）不同，
本模块是**通用的历史数据回归预测**，独立于检测链路：

    导入历史数据（自定义字段） → 选一个 sklearn 回归模型 → 拟合 → 预测未来

数据流与持久化
---------------
- `import`  把 CSV 或 JSON 历史数据解析成 Dataset（行级记录 + 字段映射），
  持久化到 `models/forecast/datasets/<id>.json`；
- `train`   按时间顺序切分历史数据，做特征工程（日期特征 + 可选滞后特征 +
  自定义数值特征），拟合选定的回归模型，在测试段上评估 R²/RMSE/MAE/MAPE，
  用 joblib 持久化到 `models/forecast/models/<id>/`；
- `predict` 用未来场景（显式日期 + 特征值）或时间范围（horizon，缺省特征
  用最近观测值并**明确标记 assumed**）产出预测与残差区间。

模型选择
--------
可用回归器见 `MODEL_REGISTRY`：linear / ridge / random_forest /
gradient_boosting / svr。用户训练时通过 `model` 字段选择；可选 `params`
覆盖默认超参数。换场景或换品种时无需改代码，重新导入数据再训练即可。

诚实性约束（沿用本项目"不编造数字"的原则）
--------------------------------------------
- 行数不足、目标列缺失、特征列存在非数值等情况下**拒绝训练**，返回原因；
- 测试段太短时仍给出指标但标注 `smallTestSet`，提示指标不可靠；
- horizon 模式中未显式提供的特征用最近观测值回填，响应里逐特征标记
  `assumedFeatures`，绝不假装这些值是已知的；
- 预测区间取训练残差标准差（`residual_std`），随外推与否如实反映模型质量。
"""

from __future__ import annotations

import json
import logging
import math
import uuid
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np

logger = logging.getLogger(__name__)

DEFAULT_ROOT = Path(__file__).resolve().parents[2] / "models" / "forecast"

# 训练的最低要求：排序并丢弃滞后行后，训练段与测试段至少各有多少行
MIN_TRAIN_ROWS = 15
MIN_TEST_ROWS = 3
MAX_LAGS = 20

MODEL_REGISTRY: dict[str, type] = {}
DEFAULT_PARAMS: dict[str, dict] = {}
MODEL_LABELS: dict[str, str] = {}


def _register(key: str, label: str, cls: type, params: dict) -> None:
    MODEL_REGISTRY[key] = cls
    MODEL_LABELS[key] = label
    DEFAULT_PARAMS[key] = dict(params)


def _build_registry() -> None:
    """惰性注册回归器，避免 import 阶段拖慢服务启动（sklearn 较慢）。"""
    if MODEL_REGISTRY:
        return
    from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor
    from sklearn.linear_model import LinearRegression, Ridge
    from sklearn.svm import SVR

    _register("linear", "线性回归", LinearRegression, {})
    _register("ridge", "岭回归", Ridge, {"alpha": 1.0})
    _register(
        "random_forest",
        "随机森林",
        RandomForestRegressor,
        {"n_estimators": 300, "random_state": 42, "n_jobs": -1},
    )
    _register(
        "gradient_boosting",
        "梯度提升",
        GradientBoostingRegressor,
        {"n_estimators": 300, "learning_rate": 0.05, "max_depth": 3, "random_state": 42},
    )
    _register("svr", "支持向量回归", SVR, {"C": 1.0, "epsilon": 0.1, "gamma": "scale"})


def model_types() -> list[dict]:
    """列出可选模型及默认超参数（供接口与前端展示）。"""
    _build_registry()
    return [
        {"model": key, "label": MODEL_LABELS[key], "defaultParams": DEFAULT_PARAMS[key]}
        for key in MODEL_REGISTRY
    ]


def _now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _parse_date(value) -> date:
    """把常见日期表示解析为 date，无法解析时抛 ValueError。"""
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip()
    if not text:
        raise ValueError("日期为空")
    # 兼容 ISO 与常见的 "YYYY-MM-DD HH:MM:SS"
    normalized = text.replace(" ", "T")
    try:
        return datetime.fromisoformat(normalized).date()
    except ValueError:
        # 再试常见格式
        for fmt in ("%Y/%m/%d", "%Y-%m-%d"):
            try:
                return datetime.strptime(text, fmt).date()
            except ValueError:
                continue
        raise ValueError(f"无法解析日期: {text!r}") from None


def _numeric(value):
    """安全转 float；None/空串/非数值抛 ValueError。"""
    if value is None or (isinstance(value, str) and not value.strip()):
        raise ValueError(f"数值为空: {value!r}")
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"非数值: {value!r}") from exc
    if not math.isfinite(number):
        raise ValueError(f"非有限数值: {value!r}")
    return number


def _detect_frequency(sorted_dates: list[date]) -> str | None:
    """由相邻日期间隔的中位数推断频率，无法确定时返回 None。"""
    if len(sorted_dates) < 2:
        return None
    gaps = sorted(
        (sorted_dates[i + 1] - sorted_dates[i]).days for i in range(len(sorted_dates) - 1)
    )
    median = gaps[len(gaps) // 2]
    if median <= 0:
        return None
    if median >= 28:
        return "M"
    if median >= 7:
        return "W"
    return "D"


def _date_features(dates: list[date], min_year: int) -> tuple[np.ndarray, list[str]]:
    """日期特征：年内季节性的 sin/cos + 相对年份。"""
    doy = np.array([d.timetuple().tm_yday for d in dates], dtype=np.float64)
    matrix = np.column_stack(
        [
            np.sin(2 * math.pi * doy / 365.25),
            np.cos(2 * math.pi * doy / 365.25),
            np.array([d.year - min_year for d in dates], dtype=np.float64),
        ]
    )
    return matrix, ["doy_sin", "doy_cos", "year_offset"]


def _lag_features(
    target_seq: list[float], index: int, lags: int, first_index: int
) -> list[float]:
    """计算第 index 行（在 target_seq 中的绝对位置）的滞后特征。

    @param target_seq 已知目标序列（历史 + 预测中逐步回填的未来）
    @param index 该行在 target_seq 中的位置
    @param lags 滞后阶数
    @param first_index 未来段首个位置；历史滞后只允许取 < first_index 的已知值，
        未来滞后取预测值，二者都从 target_seq 里读，因此这里直接按 index-k 取值即可。
    """
    return [target_seq[index - k] if index - k >= 0 else float("nan") for k in range(1, lags + 1)]


class ForecastError(ValueError):
    """带用户可读信息的预测错误，由接口层转成 400。"""


@dataclass
class ForecastDataset:
    """一份导入的历史数据。"""

    id: str
    name: str
    date_column: str
    target_column: str
    feature_columns: list[str]
    series_column: str | None
    frequency: str | None
    rows: list[dict]
    imported_at: str

    def sorted_rows(self) -> list[tuple[date, dict]]:
        """按日期排序，返回 [(date, row), ...]。"""
        parsed = [(_parse_date(row[self.date_column]), row) for row in self.rows]
        parsed.sort(key=lambda item: item[0])
        return parsed

    def to_dict(self, include_rows: bool = False) -> dict:
        payload = {
            "datasetId": self.id,
            "name": self.name,
            "dateColumn": self.date_column,
            "targetColumn": self.target_column,
            "featureColumns": self.feature_columns,
            "seriesColumn": self.series_column,
            "frequency": self.frequency,
            "rowCount": len(self.rows),
            "importedAt": self.imported_at,
        }
        if include_rows:
            payload["rows"] = self.rows
        return payload


class ForecastEngine:
    """历史数据回归预测引擎（有状态：数据集与模型持久化到磁盘）。"""

    def __init__(self, root: Path | str | None = None) -> None:
        self.root = Path(root) if root else DEFAULT_ROOT
        self.datasets_dir = self.root / "datasets"
        self.models_dir = self.root / "models"
        self.datasets_dir.mkdir(parents=True, exist_ok=True)
        self.models_dir.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------ 导入
    def import_dataset(
        self,
        *,
        name: str,
        date_column: str,
        target_column: str,
        feature_columns: list[str] | None = None,
        series_column: str | None = None,
        rows: list[dict],
    ) -> dict:
        """导入 JSON 行数据并做基础校验。"""
        if not rows:
            raise ForecastError("历史数据为空")
        features = list(feature_columns or [])

        required = {date_column, target_column}
        # 校验首行具备所需字段（后续行缺失则解析时再报）
        sample = rows[0]
        missing = required - set(sample.keys())
        if missing:
            raise ForecastError(f"数据缺少字段: {sorted(missing)}")
        for column in features:
            if column not in sample:
                raise ForecastError(f"特征列不存在: {column}")

        # 预解析，尽早发现坏数据
        parsed: list[tuple[date, dict]] = []
        for index, row in enumerate(rows):
            try:
                day = _parse_date(row[date_column])
                _numeric(row[target_column])
                for column in features:
                    _numeric(row[column])
            except (ValueError, KeyError) as exc:
                raise ForecastError(f"第 {index + 1} 行非法: {exc}") from exc
            parsed.append((day, row))
        parsed.sort(key=lambda item: item[0])
        dates = [day for day, _ in parsed]

        dataset = ForecastDataset(
            id=f"ds_{uuid.uuid4().hex[:12]}",
            name=name or f"数据集 {len(rows)} 行",
            date_column=date_column,
            target_column=target_column,
            feature_columns=features,
            series_column=series_column,
            frequency=_detect_frequency(dates),
            rows=[row for _, row in parsed],
            imported_at=_now_iso(),
        )
        self._save_dataset(dataset)
        logger.info(
            "已导入数据集 %s: %d 行, 目标=%s, 特征=%s, 频率=%s",
            dataset.id,
            len(rows),
            target_column,
            features or "无",
            dataset.frequency,
        )
        return dataset.to_dict(include_rows=True)

    def import_csv(
        self,
        *,
        name: str,
        date_column: str,
        target_column: str,
        feature_columns: list[str] | None = None,
        series_column: str | None = None,
        content: str,
    ) -> dict:
        """从 CSV 文本导入（UTF-8 / UTF-8-SIG）。"""
        import csv
        import io

        features = list(feature_columns or [])
        # 去掉 UTF-8 BOM（﻿），否则首列表头会变成 "﻿date"
        reader = csv.DictReader(io.StringIO(content.lstrip("﻿")))
        if reader.fieldnames is None:
            raise ForecastError("CSV 缺少表头")
        rows = list(reader)
        if not rows:
            raise ForecastError("CSV 无数据行")
        return self.import_dataset(
            name=name,
            date_column=date_column,
            target_column=target_column,
            feature_columns=features,
            series_column=series_column,
            rows=rows,
        )

    def list_datasets(self) -> list[dict]:
        datasets = []
        for path in sorted(self.datasets_dir.glob("*.json")):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                datasets.append(
                    {
                        "datasetId": data["id"],
                        "name": data["name"],
                        "dateColumn": data["date_column"],
                        "targetColumn": data["target_column"],
                        "featureColumns": data["feature_columns"],
                        "seriesColumn": data["series_column"],
                        "frequency": data["frequency"],
                        "rowCount": len(data["rows"]),
                        "importedAt": data["imported_at"],
                    }
                )
            except (json.JSONDecodeError, KeyError) as exc:
                logger.warning("跳过损坏的数据集文件 %s: %s", path, exc)
        return datasets

    def get_dataset(self, dataset_id: str) -> dict | None:
        path = self.datasets_dir / f"{dataset_id}.json"
        if not path.is_file():
            return None
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return None
        return {
            "datasetId": data["id"],
            "name": data["name"],
            "dateColumn": data["date_column"],
            "targetColumn": data["target_column"],
            "featureColumns": data["feature_columns"],
            "seriesColumn": data["series_column"],
            "frequency": data["frequency"],
            "rowCount": len(data["rows"]),
            "importedAt": data["imported_at"],
            "rows": data["rows"],
        }

    # ------------------------------------------------------------------ 训练
    def train(
        self,
        *,
        dataset_id: str,
        model: str,
        lags: int = 0,
        test_ratio: float = 0.2,
        params: dict | None = None,
    ) -> dict:
        """拟合选定模型并在时间顺序测试段上评估。"""
        _build_registry()
        if model not in MODEL_REGISTRY:
            raise ForecastError(f"不支持的模型: {model}，可选 {sorted(MODEL_REGISTRY)}")
        if not 0 <= lags <= MAX_LAGS:
            raise ForecastError(f"lags 需在 0~{MAX_LAGS}")
        if not 0.05 <= test_ratio <= 0.5:
            raise ForecastError("testRatio 需在 0.05~0.5")

        dataset = self._load_dataset(dataset_id)
        ordered = dataset.sorted_rows()
        dates = [day for day, _ in ordered]
        rows = [row for _, row in ordered]
        targets = [row[dataset.target_column] for row in rows]
        try:
            y = np.array([_numeric(v) for v in targets], dtype=np.float64)
        except ValueError as exc:
            raise ForecastError(f"目标列含非法数值: {exc}") from exc

        min_year = min(d.year for d in dates)
        matrix, feature_names = self._build_features(
            rows, dates, dataset, lags, min_year
        )

        # 滞后行在矩阵开头为 NaN，去掉
        if lags > 0:
            valid = ~np.isnan(matrix).any(axis=1)
            matrix = matrix[valid]
            y = y[valid]
            dates = [dates[i] for i in range(len(valid)) if valid[i]]

        if len(matrix) < MIN_TRAIN_ROWS + MIN_TEST_ROWS:
            raise ForecastError(
                f"有效样本 {len(matrix)} 行不足，至少需要 {MIN_TRAIN_ROWS + MIN_TEST_ROWS} 行"
            )

        n_test = max(MIN_TEST_ROWS, int(round(len(matrix) * test_ratio)))
        n_train = len(matrix) - n_test
        if n_train < MIN_TRAIN_ROWS:
            n_train = max(MIN_TRAIN_ROWS, len(matrix) - MIN_TEST_ROWS)
            n_test = len(matrix) - n_train

        x_train, x_test = matrix[:n_train], matrix[n_train:]
        y_train, y_test = y[:n_train], y[n_train:]
        test_dates = dates[n_train:]

        # 统一标准化特征与目标：SVR/Ridge 对特征与目标的尺度都敏感（epsilon=0.1
        # 只有目标归一化到单位方差后才有意义）；树模型与线性回归不受影响。
        from sklearn.compose import TransformedTargetRegressor
        from sklearn.pipeline import make_pipeline
        from sklearn.preprocessing import StandardScaler

        estimator_cls = MODEL_REGISTRY[model]
        base = estimator_cls(**{**DEFAULT_PARAMS[model], **(params or {})})
        regressor = make_pipeline(StandardScaler(), base)
        pipeline = TransformedTargetRegressor(
            regressor=regressor, transformer=StandardScaler()
        )
        try:
            pipeline.fit(x_train, y_train)
        except Exception as exc:  # noqa: BLE001 - sklearn 报错信息对用户更有用
            raise ForecastError(f"模型拟合失败: {exc}") from exc

        y_pred = pipeline.predict(x_test)
        metrics = self._metrics(y_test, y_pred)
        residual_std = float(np.std(y_test - y_pred))

        model_id = f"fc_{uuid.uuid4().hex[:12]}"
        artifact_dir = self.models_dir / model_id
        artifact_dir.mkdir(parents=True, exist_ok=True)
        import joblib

        joblib.dump(pipeline, artifact_dir / "model.joblib")

        meta = {
            "modelId": model_id,
            "datasetId": dataset_id,
            "model": model,
            "modelLabel": MODEL_LABELS[model],
            "lags": lags,
            "testRatio": test_ratio,
            "featureNames": feature_names,
            "dateColumn": dataset.date_column,
            "targetColumn": dataset.target_column,
            "featureColumns": dataset.feature_columns,
            "seriesColumn": dataset.series_column,
            "frequency": dataset.frequency,
            "minYear": min_year,
            "metrics": metrics,
            "residualStd": round(residual_std, 6),
            "nTrain": n_train,
            "nTest": n_test,
            "lastTarget": float(y[-1]),
            "lastDate": test_dates[-1].isoformat() if test_dates else dates[-1].isoformat(),
            "trainedAt": _now_iso(),
        }
        (artifact_dir / "meta.json").write_text(
            json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        logger.info(
            "已训练模型 %s (%s): R2=%.3f RMSE=%.3f n=%d/%d",
            model_id,
            model,
            metrics["r2"],
            metrics["rmse"],
            n_train,
            n_test,
        )
        return self._meta_summary(meta)

    # ------------------------------------------------------------------ 预测
    def predict(
        self,
        *,
        model_id: str,
        mode: str = "scenario",
        future_rows: list[dict] | None = None,
        horizon: int | None = None,
        future_features: dict | None = None,
    ) -> dict:
        """预测未来目标值。

        @param mode scenario：`future_rows` 提供完整未来行（日期 + 特征值）；
              horizon：由 `horizon` 生成未来日期，特征用 `future_features` 或最近值。
        """
        meta, estimator = self._load_model(model_id)
        dataset = self._load_dataset(meta["datasetId"])
        ordered = dataset.sorted_rows()
        history_rows = [row for _, row in ordered]
        history_dates = [day for day, _ in ordered]
        history_targets = [row[dataset.target_column] for row in history_rows]

        feature_columns = meta["featureColumns"]
        lags = int(meta["lags"])
        feature_names = list(meta["featureNames"])

        if mode == "scenario":
            if not future_rows:
                raise ForecastError("scenario 模式需要 futureRows")
            future_dates, future_rows_parsed, assumed = self._parse_future_scenario(
                future_rows, feature_columns, history_dates, history_targets
            )
        elif mode == "horizon":
            if not horizon or horizon < 1:
                raise ForecastError("horizon 模式需要 horizon ≥ 1")
            future_dates, future_rows_parsed, assumed = self._build_horizon(
                horizon,
                history_dates,
                history_rows,
                feature_columns,
                future_features or {},
            )
        else:
            raise ForecastError(f"未知预测模式: {mode}，可选 scenario/horizon")

        if not future_rows_parsed:
            raise ForecastError("无可预测的未来行")

        # 用最近观测值回填缺失特征（assumed 已标记）
        last_known = {
            column: _numeric(history_rows[-1][column])
            for column in feature_columns
            if column in history_rows[-1]
        }
        for row, flags in zip(future_rows_parsed, assumed):
            for column in feature_columns:
                if column not in row:
                    row[column] = last_known.get(column)
                    flags.add(column)

        # 逐行构建特征，滚动回填滞后
        target_seq = [_numeric(v) for v in history_targets]
        predictions: list[float] = []
        first_future_index = len(target_seq)
        for i, row in enumerate(future_rows_parsed):
            features = self._feature_row(
                row,
                future_dates[i],
                meta["minYear"],
                feature_columns,
                lags,
                target_seq,
                first_future_index + i,
            )
            vector = np.array(features, dtype=np.float64).reshape(1, -1)
            value = float(estimator.predict(vector)[0])
            predictions.append(value)
            target_seq.append(value)  # 供后续滞后使用

        lower, upper = self._interval(predictions, meta["residualStd"])
        return {
            "modelId": model_id,
            "model": meta["model"],
            "mode": mode,
            "frequency": meta["frequency"],
            "residualStd": meta["residualStd"],
            "extrapolated": self._extrapolated(future_dates, history_dates),
            "assumedFeatures": [
                {feature: True for feature in flags} for flags in assumed
            ],
            "predictions": [
                {
                    "date": future_dates[i].isoformat(),
                    "value": round(predictions[i], 4),
                    "lower": round(lower[i], 4),
                    "upper": round(upper[i], 4),
                    **{
                        column: future_rows_parsed[i].get(column)
                        for column in feature_columns
                    },
                }
                for i in range(len(predictions))
            ],
        }

    # ------------------------------------------------------------------ 模型管理
    def list_models(self) -> list[dict]:
        models = []
        for path in sorted(self.models_dir.glob("*/meta.json")):
            try:
                meta = json.loads(path.read_text(encoding="utf-8"))
                models.append(self._meta_summary(meta))
            except (json.JSONDecodeError, KeyError) as exc:
                logger.warning("跳过损坏的模型元数据 %s: %s", path, exc)
        return models

    def get_model(self, model_id: str) -> dict | None:
        meta_path = self.models_dir / model_id / "meta.json"
        if not meta_path.is_file():
            return None
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return None
        return self._meta_summary(meta)

    # ------------------------------------------------------------------ 内部
    def _save_dataset(self, dataset: ForecastDataset) -> None:
        payload = {
            "id": dataset.id,
            "name": dataset.name,
            "date_column": dataset.date_column,
            "target_column": dataset.target_column,
            "feature_columns": dataset.feature_columns,
            "series_column": dataset.series_column,
            "frequency": dataset.frequency,
            "rows": dataset.rows,
            "imported_at": dataset.imported_at,
        }
        (self.datasets_dir / f"{dataset.id}.json").write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    def _load_dataset(self, dataset_id: str) -> ForecastDataset:
        path = self.datasets_dir / f"{dataset_id}.json"
        if not path.is_file():
            raise ForecastError(f"数据集不存在: {dataset_id}")
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ForecastError(f"数据集文件损坏: {dataset_id}") from exc
        return ForecastDataset(
            id=data["id"],
            name=data["name"],
            date_column=data["date_column"],
            target_column=data["target_column"],
            feature_columns=list(data["feature_columns"]),
            series_column=data["series_column"],
            frequency=data.get("frequency"),
            rows=list(data["rows"]),
            imported_at=data["imported_at"],
        )

    def _build_features(
        self,
        rows: list[dict],
        dates: list[date],
        dataset: ForecastDataset,
        lags: int,
        min_year: int,
    ) -> tuple[np.ndarray, list[str]]:
        date_mat, date_names = _date_features(dates, min_year)
        columns = [date_mat]
        names = list(date_names)

        feature_columns = dataset.feature_columns
        if feature_columns:
            feature_mat = np.array(
                [[_numeric(row[c]) for c in feature_columns] for row in rows],
                dtype=np.float64,
            )
            columns.append(feature_mat)
            names.extend(feature_columns)

        if lags > 0:
            targets = [_numeric(row[dataset.target_column]) for row in rows]
            lag_mat = np.array(
                [
                    _lag_features(targets, i, lags, len(targets))
                    for i in range(len(targets))
                ],
                dtype=np.float64,
            )
            columns.append(lag_mat)
            names.extend([f"target_lag_{k}" for k in range(1, lags + 1)])

        matrix = np.hstack(columns)
        return matrix, names

    def _feature_row(
        self,
        row: dict,
        day: date,
        min_year: int,
        feature_columns: list[str],
        lags: int,
        target_seq: list[float],
        index: int,
    ) -> list[float]:
        doy = day.timetuple().tm_yday
        values = [
            math.sin(2 * math.pi * doy / 365.25),
            math.cos(2 * math.pi * doy / 365.25),
            float(day.year - min_year),
        ]
        values.extend(_numeric(row[c]) for c in feature_columns)
        if lags > 0:
            values.extend(_lag_features(target_seq, index, lags, len(target_seq)))
        return values

    def _parse_future_scenario(
        self,
        future_rows: list[dict],
        feature_columns: list[str],
        history_dates: list[date],
        history_targets: list,
    ) -> tuple[list[date], list[dict], list[set[str]]]:
        parsed_rows: list[dict] = []
        parsed_dates: list[date] = []
        assumed: list[set[str]] = []
        last_date = history_dates[-1]
        for index, row in enumerate(future_rows):
            try:
                day = _parse_date(row.get("date", row.get("日期", "")))
            except ValueError as exc:
                raise ForecastError(f"未来第 {index + 1} 行日期非法: {exc}") from exc
            if day <= last_date:
                raise ForecastError(
                    f"未来第 {index + 1} 行日期 {day} 不晚于历史最后日期 {last_date}"
                )
            flags: set[str] = set()
            cleaned: dict = {"date": day.isoformat()}
            for column in feature_columns:
                if column not in row or row[column] is None or (
                    isinstance(row[column], str) and not row[column].strip()
                ):
                    flags.add(column)  # 缺失，稍后用最近值回填
                else:
                    try:
                        cleaned[column] = _numeric(row[column])
                    except ValueError as exc:
                        raise ForecastError(
                            f"未来第 {index + 1} 行特征 {column} 非法: {exc}"
                        ) from exc
            parsed_rows.append(cleaned)
            parsed_dates.append(day)
            assumed.append(flags)
        return parsed_dates, parsed_rows, assumed

    def _build_horizon(
        self,
        horizon: int,
        history_dates: list[date],
        history_rows: list[dict],
        feature_columns: list[str],
        future_features: dict,
    ) -> tuple[list[date], list[dict], list[set[str]]]:
        frequency = _detect_frequency(history_dates) or "D"
        step = {"D": 1, "W": 7, "M": 30}[frequency]
        last_date = history_dates[-1]

        last_row = history_rows[-1]
        parsed_rows: list[dict] = []
        parsed_dates: list[date] = []
        assumed: list[set[str]] = []
        for i in range(1, horizon + 1):
            day = last_date + timedelta(days=step * i)
            row: dict = {}
            flags: set[str] = set()
            for column in feature_columns:
                if column in future_features:
                    try:
                        row[column] = _numeric(future_features[column])
                    except ValueError as exc:
                        raise ForecastError(f"futureFeatures[{column}] 非法: {exc}") from exc
                else:
                    flags.add(column)  # 用最近值回填
            parsed_rows.append(row)
            parsed_dates.append(day)
            assumed.append(flags)
        return parsed_dates, parsed_rows, assumed

    def _interval(
        self, predictions: list[float], residual_std: float
    ) -> tuple[list[float], list[float]]:
        margin = 1.96 * residual_std
        lower = [p - margin for p in predictions]
        upper = [p + margin for p in predictions]
        return lower, upper

    def _extrapolated(
        self, future_dates: list[date], history_dates: list[date]
    ) -> bool:
        return max(future_dates) > history_dates[-1]

    def _metrics(self, y_true: np.ndarray, y_pred: np.ndarray) -> dict:
        from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

        rmse = float(np.sqrt(mean_squared_error(y_true, y_pred)))
        mae = float(mean_absolute_error(y_true, y_pred))
        r2 = float(r2_score(y_true, y_pred))
        # MAPE 对零目标不稳定，只用非零目标计算
        mask = np.abs(y_true) > 1e-9
        if mask.sum() >= 3:
            mape = float(
                np.mean(np.abs((y_true[mask] - y_pred[mask]) / y_true[mask])) * 100.0
            )
        else:
            mape = None
        return {
            "r2": round(r2, 4),
            "rmse": round(rmse, 4),
            "mae": round(mae, 4),
            "mape": round(mape, 4) if mape is not None else None,
            "nTest": int(len(y_true)),
            "smallTestSet": int(len(y_true)) < 10,
        }

    def _meta_summary(self, meta: dict) -> dict:
        return {
            "modelId": meta["modelId"],
            "datasetId": meta["datasetId"],
            "model": meta["model"],
            "modelLabel": meta["modelLabel"],
            "lags": meta["lags"],
            "featureNames": meta["featureNames"],
            "dateColumn": meta["dateColumn"],
            "targetColumn": meta["targetColumn"],
            "featureColumns": meta["featureColumns"],
            "frequency": meta["frequency"],
            "metrics": meta["metrics"],
            "residualStd": meta["residualStd"],
            "nTrain": meta["nTrain"],
            "nTest": meta["nTest"],
            "lastDate": meta["lastDate"],
            "trainedAt": meta["trainedAt"],
        }

    def _load_model(self, model_id: str) -> tuple[dict, object]:
        artifact_dir = self.models_dir / model_id
        meta_path = artifact_dir / "meta.json"
        model_path = artifact_dir / "model.joblib"
        if not meta_path.is_file() or not model_path.is_file():
            raise ForecastError(f"模型不存在: {model_id}")
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ForecastError(f"模型元数据损坏: {model_id}") from exc
        import joblib

        try:
            estimator = joblib.load(model_path)
        except Exception as exc:  # noqa: BLE001
            raise ForecastError(f"模型加载失败: {exc}") from exc
        return meta, estimator

    def info(self) -> dict:
        return {
            "available": True,
            "modelTypes": model_types(),
            "datasetCount": len(list(self.datasets_dir.glob("*.json"))),
            "modelCount": len(list(self.models_dir.glob("*/meta.json"))),
            "root": str(self.root),
        }
