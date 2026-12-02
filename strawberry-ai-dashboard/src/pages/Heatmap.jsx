import { useState } from 'react'
import { Layers3, MapPin, SlidersHorizontal } from 'lucide-react'
import Panel from '../components/Panel'
import { greenhouseRows } from '../data/mockData'

function colorFor(value) {
  if (value >= 85) return '#fb5572'
  if (value >= 70) return '#f5a94d'
  if (value >= 55) return '#36c6a1'
  return '#3288b8'
}

export default function Heatmap() {
  const [selected, setSelected] = useState({ row: 0, layer: 3 })
  const current = greenhouseRows[selected.row]
  const value = current.layers[selected.layer]
  return <div className="page-content">
    <div className="welcome-row"><div><div className="eyebrow">SPATIAL ANALYTICS / GREENHOUSE MAP</div><h2>棚区空间热力 <span className="live-pill"><i />模拟分布</span></h2><p>按棚栋与种植层查看成熟果分布指数，定位高产区域。</p></div><div className="select-chip"><SlidersHorizontal size={15}/>成熟果分布指数</div></div>
    <div className="heatmap-layout">
      <Panel title="棚区分布总览" extra={<span className="panel-extra-muted">4 个棚区 · 24 个种植层</span>} className="heatmap-main">
        <div className="heatmap-legend"><span>低</span><i style={{background:'#3288b8'}}/><i style={{background:'#36c6a1'}}/><i style={{background:'#f5a94d'}}/><i style={{background:'#fb5572'}}/><span>高</span></div>
        <div className="heatmap-grid">{greenhouseRows.map((row,ri)=><div className="heatmap-row" key={row.name}><div className="heatmap-row-label"><MapPin size={14}/>{row.name}</div><div className="heatmap-cells">{row.layers.map((v,li)=><button key={li} onClick={()=>setSelected({row:ri,layer:li})} className={`heat-cell ${selected.row===ri&&selected.layer===li?'chosen':''}`} style={{background:colorFor(v)}}><b>{v}</b><small>第{li+1}层</small></button>)}</div></div>)}</div>
        <div className="map-axis"><span>种植层 01</span><span>种植层 02</span><span>种植层 03</span><span>种植层 04</span><span>种植层 05</span><span>种植层 06</span></div>
        <div className="map-note"><Layers3 size={15}/>点击色块查看对应棚区和种植层的模拟数据。</div>
      </Panel>
      <Panel title="区域详情" extra={<span className="panel-extra-muted">已选中区域</span>}>
        <div className="zone-detail"><div className="zone-icon"><MapPin size={20}/></div><h3>{current.name}</h3><p>第 {selected.layer+1} 层 / 种植区域</p><div className="zone-score" style={{color:colorFor(value)}}>{value}<small> / 100</small></div><span>成熟果分布指数</span><div className="zone-progress"><i style={{width:`${value}%`,background:colorFor(value)}}/></div><div className="zone-facts"><div><span>区域状态</span><b>正常</b></div><div><span>成熟度等级</span><b>{value>=85?'高':value>=65?'中':'偏低'}</b></div><div><span>数据来源</span><b>模拟数据</b></div></div></div>
      </Panel>
    </div>
    <div className="footnote">空间热力图当前使用模拟指数。真实定位需要机器人/无人机位姿、棚区布局图、相机标定及植株/种植层编码。</div>
  </div>
}