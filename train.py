from ultralytics import YOLO
import os

def main():
    data_path = "dataset/data.yaml"
    # 固定输出到当前项目根目录下的 run
    save_root = os.path.abspath("./run")
    model = YOLO("yolov8n.pt")

    results = model.train(
        data=data_path,
        epochs=100,
        imgsz=640,
        batch=8,
        device=0,
        workers=0,
        project=save_root,   
        name="v8n_strawberry_base",
        exist_ok=True,
        conf=0.25
    )

    print(f"✅ 训练完成，保存目录：{results.save_dir}")
    print(f"📌 best.pt：{results.save_dir / 'weights' / 'best.pt'}")
    print(f"📌 mAP50 all: {results.results_dict['metrics/mAP50(B)']:.4f}")
    return results



if __name__ == "__main__":
    main()