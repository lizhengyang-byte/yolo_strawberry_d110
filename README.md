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

## Ultralytics


