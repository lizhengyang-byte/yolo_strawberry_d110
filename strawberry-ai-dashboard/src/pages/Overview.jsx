import { useMemo } from 'react'
import {
  AreaChart, Area, XAxis, YAxis, CartesianGrid, Tooltip,
  ResponsiveContainer, PieChart, Pie, Cell
} from 'recharts'
import {
  ArrowUpRight, Boxes, Camera, CheckCircle2, Clock3,
  Leaf, Scale, Target, ScanLine, Sprout
} from 'lucide-react'
import Panel from '../components/Panel'
import { useBackendHealth } from '../hooks/BackendHealth'
import { summary, yieldData, greenhouseRows } from '../data/mockData'

const maturity = [
  { name: '青果', value: summary.green, color: '#8EBD91' },
  { name: '转色果', value: summary.turning, color: '#D9A64A' },
  { name: '成熟果', value: summary.ripe, color: '#D85B58' },
]

function Metric({ label, value, unit, icon: Icon, trend, color }) {
  return (
    <div className="metric-card">
      <div className="metric-top">
        <span>{label}</span>
        <div className={`metric-icon ${color}`}><Icon size={18} /></div>
      </div>
      <div className="metric-value">{value}<small>{unit}</small></div>
      <div className="metric-foot">
        <span className="trend"><ArrowUpRight size={13} />{trend}</span>
        <span>较昨日</span>
      </div>
    </div>
  )
}

export default function Overview() {
  const total = useMemo(() => maturity.reduce((a, b) => a + b.value, 0), [])
  const health = useBackendHealth()
  const offline = health.phase === 'offline'
  const starting = health.phase === 'starting'

  return (
    <div className="page-content overview-page">
      <section className="overview-hero">
        <div className="overview-hero-shade" />
        <div className="hero-copy">
          <span className="hero-kicker"><Sprout size={14} /> SMART GREENHOUSE · AI VISION</span>
          <h1>让每一颗草莓，都被精准看见</h1>
          <p>基于机器视觉的草莓生长监测与产量预测平台</p>
          <div className="hero-tags">
            <span><i /> 温室环境监测</span>
            <span><ScanLine size={13} /> AI 果实识别</span>
            <span><Leaf size={13} /> 采收趋势预测</span>
          </div>
        </div>
        <div className="hero-status">
          <span className={`hero-status-dot ${offline ? 'offline' : ''}`} />
          <span>{health.online ? (starting ? '算法模型加载中' : '算法服务已在线') : offline ? '算法服务未连接' : '正在探测算法服务'}</span>
          <small>{health.online ? `YOLO ${health.modelVersion || 'API'}${health.device ? ` · ${health.device}` : ''}` : '127.0.0.1:8000'}</small>
        </div>
      </section>

      <div className="welcome-row">
        <div>
          <div className="eyebrow">GREENHOUSE OVERVIEW / 生产态势</div>
          <h2>今日生产概况 <span className="live-pill"><i />模拟数据</span></h2>
          <p>实时掌握草莓生长状态、果实成熟度与采收趋势。</p>
        </div>
        <div className="select-chip">全部棚区 <span>⌄</span></div>
      </div>

      <div className="metric-grid">
        <Metric label="累计识别果实" value={summary.total.toLocaleString()} unit="颗" icon={Boxes} trend="+8.6%" color="blue" />
        <Metric label="今日预计采收量" value={summary.todayKg} unit="kg" icon={Scale} trend="+5.2%" color="pink" />
        <Metric label="未来 7 天预计上市" value={summary.next7Kg} unit="kg" icon={Leaf} trend="+12.4%" color="green" />
        <Metric label="模型平均置信度" value={summary.confidence} unit="%" icon={Target} trend="+1.8%" color="purple" />
      </div>

      <div className="overview-grid">
        <Panel title="未来 14 天产量趋势" extra={<span className="legend"><i className="legend-dot pink-dot" />预计上市量（kg）</span>} className="yield-panel">
          <div className="chart-summary"><b>{summary.next14Kg}<small>kg</small></b><span>未来 14 天预计总上市量</span></div>
          <div className="chart-wrap">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={yieldData} margin={{ top: 10, right: 8, left: -18, bottom: 0 }}>
                <defs><linearGradient id="yieldFill" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#D85B58" stopOpacity={0.24} /><stop offset="100%" stopColor="#D85B58" stopOpacity={0} /></linearGradient></defs>
                <CartesianGrid stroke="#E8EEE7" strokeDasharray="3 5" vertical={false} />
                <XAxis dataKey="day" tick={{ fill: '#89958A', fontSize: 11 }} axisLine={false} tickLine={false} />
                <YAxis tick={{ fill: '#89958A', fontSize: 11 }} axisLine={false} tickLine={false} />
                <Tooltip contentStyle={{ background: '#FFFFFF', border: '1px solid #E2E9E0', borderRadius: 10, color: '#26352E' }} />
                <Area type="monotone" dataKey="forecast" name="预计上市量" stroke="#C85B58" strokeWidth={2.5} fill="url(#yieldFill)" />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </Panel>

        <Panel title="果实成熟度分布" extra={<span className="panel-extra-muted">共 {total.toLocaleString()} 颗</span>}>
          <div className="maturity-content">
            <div className="donut-wrap">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart><Pie data={maturity} dataKey="value" nameKey="name" innerRadius="69%" outerRadius="91%" paddingAngle={4} stroke="none">
                  {maturity.map(d => <Cell key={d.name} fill={d.color} />)}
                </Pie><Tooltip contentStyle={{ background: '#FFFFFF', border: '1px solid #E2E9E0', borderRadius: 10, color: '#26352E' }} /></PieChart>
              </ResponsiveContainer>
              <div className="donut-center"><b>{Math.round(summary.ripe / total * 100)}<small>%</small></b><span>成熟果占比</span></div>
            </div>
            <div className="maturity-legend">{maturity.map(d => <div key={d.name}><i style={{ background: d.color }} /><span>{d.name}</span><b>{d.value}<small>颗</small></b></div>)}</div>
          </div>
        </Panel>

        <Panel title="温室种植区域" extra={<span className="status-ok"><i />4 个棚区在线</span>} className="greenhouse-panel">
          <div className="greenhouse-list">{greenhouseRows.map((row, idx) =>
            <div className="greenhouse-row" key={row.name}>
              <div className="gh-name"><span className="gh-icon">温室</span><b>{row.name}</b><small>第 {idx + 1} 号区域</small></div>
              <div className="gh-bars">{row.layers.map((v, i) => <div key={i} title={`种植层 ${i + 1}: ${v}%`}><span style={{ height: `${v}%` }} /></div>)}</div>
              <span className="gh-percent">{Math.round(row.layers.reduce((a, b) => a + b, 0) / 6)}%</span>
            </div>
          )}</div>
          <div className="gh-axis"><span>种植层 01</span><span>种植层 06</span><span>成熟果分布指数</span></div>
        </Panel>

        <Panel title="系统运行状态" extra={<span className="panel-extra-muted">{health.checkedAt ? '已实时探测 /healthz' : '正在探测'}</span>}>
          <div className="system-list">
            <div><span className="system-icon cyan"><Camera size={16} /></span><div><b>视频采集模块</b><small>浏览器本地导入</small></div><em className="state-tag">就绪</em></div>
            <div><span className="system-icon green"><Target size={16} /></span><div><b>YOLO 检测模型</b><small>{health.online ? `${health.modelVersion || '已加载'}${health.device ? ` · ${health.device}` : ''}` : '算法服务未连接'}</small></div><em className={`state-tag ${starting ? '' : 'warn'}`}>{health.online ? (starting ? '加载中' : '在线') : '未连接'}</em></div>
            <div><span className="system-icon violet"><Clock3 size={16} /></span><div><b>预测服务</b><small>基于演示数据的趋势推算</small></div><em className="state-tag">演示中</em></div>
            <div><span className="system-icon green"><CheckCircle2 size={16} /></span><div><b>数据存储</b><small>前端本地数据</small></div><em className="state-tag">正常</em></div>
          </div>
        </Panel>
      </div>

      <div className="footnote">注：产量与成熟度统计仍为前端演示数据；"视频智能识别"页面已接入真实 YOLOv8 算法服务（127.0.0.1:8000），模型状态为实时探测结果。</div>
    </div>
  )
}
