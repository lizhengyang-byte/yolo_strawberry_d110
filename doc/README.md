# API 文档

本目录由脚本自动生成，请勿手工编辑。

| 文件 | 说明 |
| --- | --- |
| `openapi.json` | FastAPI 根据路由与 Pydantic 模型自动生成的 OpenAPI 规范 |
| `api.html` | 独立 Swagger UI 页面，规范已内嵌，可直接双击打开（需联网加载 CDN 资源） |

重新生成：

```bash
python -m webtask.export_openapi
```

也可以直接启动服务后访问 <http://127.0.0.1:8000/docs>。
