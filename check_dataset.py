from ultralytics import YOLO

model = YOLO("yolov8n.pt")
# 只跑验证，不训练，检查标注、路径是否正常
model.val(data="./dataset/data.yaml", imgsz=640)
