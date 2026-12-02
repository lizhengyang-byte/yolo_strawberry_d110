import { BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, LineChart, Line, Legend } from 'recharts'
import { CalendarDays, Download, Scale, TrendingUp } from 'lucide-react'
import Panel from '../components/Panel'
import { yieldData, summary } from '../data/mockData'

export default function Yield() {
  return <div className="page-content">
    <div className="welcome-row"><div><div className="eyebrow">YIELD FORECAST / HARVEST PLANNING</div><h2>产量预测分析 <span className="live-pill"><i />模拟预测</span></h2><p>根据成熟度分布与模拟生长趋势，展示未来上市量。</p></div><div className="select-chip"><CalendarDays size={15}/>未来 14 天 <span>⌄</span></div></div>
    <div className="metric-grid three">
      <div className="metric-card"><div className="metric-top"><span>今日预计采收量</span><div className="metric-icon pink"><Scale size={18}/></div></div><div className="metric-value">{summary.todayKg}<small>kg</small></div><div className="metric-foot">成熟果估算重量</div></div>
      <div className="metric-card"><div className="metric-top"><span>未来 7 天上市量</span><div className="metric-icon green"><TrendingUp size={18}/></div></div><div className="metric-value">{summary.next7Kg}<small>kg</small></div><div className="metric-foot">短期采收计划参考</div></div>
      <div className="metric-card"><div className="metric-top"><span>未来 14 天上市量</span><div className="metric-icon blue"><CalendarDays size={18}/></div></div><div className="metric-value">{summary.next14Kg}<small>kg</small></div><div className="metric-foot">中短期产量趋势参考</div></div>
    </div>
    <div className="yield-analysis-grid">
      <Panel title="未来 14 天预计上市量" extra={<span className="legend"><i className="legend-dot pink-dot"/>预测重量（kg）</span>} className="large-chart-panel">
        <div className="large-chart"><ResponsiveContainer width="100%" height="100%"><LineChart data={yieldData} margin={{ top: 16, right: 20, left: 0, bottom: 0 }}><CartesianGrid stroke="#203044" strokeDasharray="3 5" vertical={false}/><XAxis dataKey="day" tick={{ fill: '#8192a6', fontSize: 11 }} axisLine={false} tickLine={false}/><YAxis tick={{ fill: '#8192a6', fontSize: 11 }} axisLine={false} tickLine={false}/><Tooltip contentStyle={{ background: '#101e2e', border: '1px solid #26394e', borderRadius: 10 }}/><Line type="monotone" dataKey="forecast" name="预计上市量" stroke="#fb6680" strokeWidth={3} dot={{ r: 3, fill: '#fb6680', strokeWidth: 0 }} activeDot={{ r: 6 }}/></LineChart></ResponsiveContainer></div>
      </Panel>
      <Panel title="每日预测量对比" extra={<span className="panel-extra-muted">kg</span>}>
        <div className="bar-chart"><ResponsiveContainer width="100%" height="100%"><BarChart data={yieldData.slice(0,7)}><CartesianGrid stroke="#203044" strokeDasharray="3 5" vertical={false}/><XAxis dataKey="day" tick={{ fill: '#8192a6', fontSize: 10 }} axisLine={false} tickLine={false}/><YAxis tick={{ fill: '#8192a6', fontSize: 10 }} axisLine={false} tickLine={false}/><Tooltip contentStyle={{ background: '#101e2e', border: '1px solid #26394e', borderRadius: 10 }}/><Bar dataKey="forecast" name="预计上市量" fill="#36c6a1" radius={[4,4,0,0]}/></BarChart></ResponsiveContainer></div>
      </Panel>
    </div>
    <Panel title="未来 14 天预测明细" extra={<button className="text-action" onClick={() => alert('原型阶段：导出功能将在后续版本接入。')}><Download size={14}/>导出报表</button>}>
      <div className="table-wrap"><table><thead><tr><th>日期</th><th>预计上市量</th><th>趋势</th><th>预测状态</th></tr></thead><tbody>{yieldData.map((d,i)=><tr key={d.day}><td>{`2026/${d.day}`}</td><td><b>{d.forecast.toFixed(1)} kg</b></td><td><span className="trend"><TrendingUp size={13}/> +{i ? (d.forecast-yieldData[i-1].forecast).toFixed(1) : '—'} kg</span></td><td><span className="table-status">模拟预测</span></td></tr>)}</tbody></table></div>
    </Panel>
    <div className="footnote">预测说明：当前曲线为演示用模拟数据。正式版本需结合连续多日果实追踪、成熟度转化率、单果称重标定和实际采收记录训练/校准预测模型。</div>
  </div>
}