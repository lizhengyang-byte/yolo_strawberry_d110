import { Bell, ChevronDown, CalendarDays, Wifi, WifiOff, Loader2 } from 'lucide-react'
import { useBackendHealth } from '../hooks/BackendHealth'

const titles = {
  overview: ['总览驾驶舱', '全局监测 · 关键指标与生产态势'],
  detection: ['视频智能识别', '视觉检测 · 果实识别与成熟度分析'],
  yield: ['产量预测分析', '产量洞察 · 未来 7—14 天上市量预测'],
  heatmap: ['棚区空间热力', '空间分析 · 各棚区果实分布情况'],
  review: ['人工复核中心', '质量控制 · 漏检、误检与低置信度样本'],
}

export default function Topbar({ page }) {
  const [title, sub] = titles[page]
  const health = useBackendHealth()
  const offline = health.phase === 'offline'
  const starting = health.phase === 'starting'
  const statusText = health.online ? (starting ? '模型加载中' : `算法服务在线${health.device ? ` · ${health.device}` : ''}`) : health.phase === 'unknown' ? '探测算法服务' : '算法服务离线'

  return <header className="topbar">
    <div><div className="page-title">{title}</div><div className="page-subtitle">{sub}</div></div>
    <div className="top-actions">
      <div className={`top-status ${offline ? 'offline' : ''}`} title={health.error || undefined}>
        {offline ? <WifiOff size={15} /> : starting ? <Loader2 size={15} /> : <Wifi size={15} />}
        <span>{statusText}</span>
      </div>
      <div className="top-date"><CalendarDays size={15} />2026 / 12 / 02</div>
      <button className="icon-button" aria-label="通知"><Bell size={17} /><i /></button>
      <div className="user-chip"><div className="avatar">AI</div><span>管理员</span><ChevronDown size={14} /></div>
    </div>
  </header>
}