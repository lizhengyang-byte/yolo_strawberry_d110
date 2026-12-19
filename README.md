# yolo_strawberry_d110

## 项目目标

期望青年团队基于植物工厂巡检机器人/无人机视频流，完成一个**草莓果实识别与短期产量预测**模型/原型。

### 1. 果实检测与计数

- 在视频帧中自动识别草莓果实（含青果、转色果、成熟果三个层级）
- 输出每株/每层的果数与成熟度分布
- 计数准确率在遮挡、反光条件下不低于人工抽检水平

### 2. 产量估算

- 结合像素面积与标定参数，估算单果重区间
- 换算出每层、每栋棚的当日可采收量与未来 7–14 天的预计上市量

### 3. 可交付形态

- 提供可运行的算法模型或轻量 Web/桌面 Demo
- 能导入一段棚内视频或接入 RTSP 流
- 输出按日期的产量预测曲线与热力分布
- 标注漏检/误检样本供农艺员复核

> 不要求改造现有环境控制系统，不要求做大规模 AI 中台，聚焦“看得准、数得清、报得出”三个核心能力。

## 数据集

[platform.ultralytics.com/lizhengyang-byte/datasets/strawberry-dataset-for-object-detection](https://platform.ultralytics.com/lizhengyang-byte/datasets/strawberry-dataset-for-object-detection)

## 运行环境

当前实测通过的运行环境如下。

| 项目 | 版本 / 配置 |
| --- | --- |
| 操作系统 | Windows 11（10.0.26300） |
| Python | 3.12.10（系统解释器，未使用虚拟环境） |
| Python 路径 | `C:\Users\30353\AppData\Local\Programs\Python\Python312\python.exe` |
| GPU | NVIDIA T1200 Laptop GPU |
| CUDA | 12.4（PyTorch `cu124` 构建） |

关键依赖版本：

| 依赖 | 版本 |
| --- | --- |
| ultralytics | 8.4.202 |
| ultralytics-platform | 0.1.102 |
| ultralytics-thop | 2.2.5 |
| torch | 2.6.0+cu124 |
| torchvision | 0.21.0+cu124 |
| opencv-python | 5.0.0.93 |
| numpy | 2.5.5 |
| aiohttp | 3.14.1 |
| PyYAML | 6.0.3 |
| Pillow | 12.3.0 |
| matplotlib | 3.11.0 |
| pandas | 2.3.3 |
| seaborn | 0.13.2 |
| scipy | 1.15.3 |
| tqdm | 4.68.3 |

复现安装：

```bash
pip install torch==2.6.0 torchvision==0.21.0 --index-url https://download.pytorch.org/whl/cu124
pip install ultralytics==8.4.202 ultralytics-platform==0.1.102 aiohttp==3.14.1
```

> `train.py` 默认 `device=0` 使用上述 NVIDIA GPU；无 GPU 时把 `device` 改成 `"cpu"`。
>
> 当前 numpy 2.5.5 高于 scipy 1.15.3 声明的上限（<2.5.0），导入 scipy 时会打印一条
> `UserWarning`；现有脚本与测试都能跑通，但升级 scipy 之前不要升级 numpy。

## 文档

| 文档 | 内容 |
| --- | --- |
| [`参赛说明.md`](参赛说明.md) | 参赛说明初稿：功能、真实指标、估算方法声明、已知局限、运行方式 |
| [`webtask/接口说明.md`](webtask/接口说明.md) | 接口契约（与 `schemas.py` 一一对应） |
| [`webtask/README.md`](webtask/README.md) | 算法服务说明：配置、经验估算算法与假设带、实测结果、已知限制 |
| [`web/README.strawberry.md`](web/README.strawberry.md) | 前端说明：页面、运行方式、演示模式 |
| [`doc/`](doc/) | 脚本生成的 OpenAPI 文档与各项实测结果 JSON（勿手工编辑） |
