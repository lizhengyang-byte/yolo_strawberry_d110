from ultralytics import YOLO

def main():
    model = YOLO("yolov8n.pt")

    results = model.train(
        data="dataset/data.yaml",
        epochs=1,
        imgsz=640,
        batch=8,
        device="cpu",
        workers=2,
        project="run",        # 根目录下 run 文件夹
        name="v8n_strawberry_base",
        exist_ok=True,
        conf=0.25
    )
    return results

if __name__ == "__main__":
    main()
