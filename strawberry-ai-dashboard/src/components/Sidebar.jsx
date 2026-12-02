import { Activity, Camera, ChartNoAxesCombined, Grid3X3, ClipboardCheck, Sprout } from 'lucide-react'
import { useBackendHealth } from '../hooks/BackendHealth'

const items = [
  { id: 'overview', label: '总览驾驶舱', icon: Grid3X3 },
  { id: 'detection', label: '视频智能识别', icon: Camera },
  { id: 'yield', label: '产量预测分析', icon: ChartNoAxesCombined },
  { id: 'heatmap', label: '棚区空间热力', icon: Activity },
  { id: 'review', label: '人工复核中心', icon: ClipboardCheck },
]

export default function Sidebar({ page, setPage }) {
  const health = useBackendHealth()
  const offline = health.phase === 'offline'
  const starting = health.phase === 'starting'
  const statusTitle = health.online ? (starting ? '算法模型加载中' : '算法服务已连接') : health.phase === 'unknown' ? '正在探测算法服务' : '算法服务未连接'
  const statusSub = health.online
    ? `${health.modelVersion || 'YOLOv8'}${health.device ? ` · ${health.device}` : ''}`
    : health.phase === 'unknown'
      ? 'Connecting · /healthz'
      : 'Offline · 127.0.0.1:8000'

  return <aside className="sidebar">
    <div className="brand">
      <div className="brand-icon"><Sprout size={22} /></div>
      <div><div className="brand-title">STRAWBERRY<span> AI</span></div><div className="brand-sub">SMART FARMING SYSTEM</div></div>
    </div>
    <div className="side-label">工作空间 / WORKSPACE</div>
    <nav className="nav-list">
      {items.map(item => {
        const Icon = item.icon
        return <button key={item.id} onClick={() => setPage(item.id)} className={`nav-item ${page === item.id ? 'active' : ''}`}>
          <Icon size={18} /><span>{item.label}</span>{page === item.id && <i />}
        </button>
      })}
    </nav>
    <div className="sidebar-bottom">
      <div className={`connection ${offline ? 'offline' : starting ? 'starting' : ''}`} title={health.error || undefined}><span className="pulse-dot" /><div><b>{statusTitle}</b><small>{statusSub}</small></div></div>
      <div className="version">STRAWBERRY AI · {health.online ? 'API 1.0' : 'DEMO 1.0'}</div>
    </div>
  </aside>
}