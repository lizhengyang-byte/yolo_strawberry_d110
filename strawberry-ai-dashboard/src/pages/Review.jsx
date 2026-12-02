import { useState } from 'react'
import { Check, Eye, Filter, Flag, Search, X } from 'lucide-react'
import Panel from '../components/Panel'
import { reviewSamples } from '../data/mockData'

export default function Review() {
  const [items, setItems] = useState(reviewSamples)
  const [filter, setFilter] = useState('全部')
  const filtered = items.filter(x => filter === '全部' || x.status === filter)
  const mark = (id, status) => setItems(old => old.map(x => x.id === id ? {...x, status} : x))
  return <div className="page-content">
    <div className="welcome-row"><div><div className="eyebrow">HUMAN-IN-THE-LOOP / QUALITY CONTROL</div><h2>人工复核中心 <span className="live-pill"><i />模拟样本</span></h2><p>对低置信度、疑似漏检和误检目标进行人工确认。</p></div><div className="select-chip"><Filter size={15}/>质量控制</div></div>
    <div className="review-summary"><div><b>{items.filter(x=>x.status==='待复核').length}</b><span>待复核样本</span></div><div><b>{items.filter(x=>x.status==='已确认').length}</b><span>已确认</span></div><div><b>{items.filter(x=>x.status==='已标记').length}</b><span>已标记</span></div></div>
    <Panel title="待复核样本列表" extra={<div className="filter-tabs">{['全部','待复核','已确认','已标记'].map(x=><button key={x} onClick={()=>setFilter(x)} className={filter===x?'on':''}>{x}</button>)}</div>}>
      <div className="table-wrap"><table><thead><tr><th>样本编号</th><th>位置</th><th>异常类型</th><th>置信度</th><th>时间</th><th>状态</th><th>操作</th></tr></thead><tbody>{filtered.map(x=><tr key={x.id}><td className="sample-id">{x.id}</td><td>{x.zone}</td><td><span className="issue-tag">{x.type}</span></td><td>{x.confidence}</td><td>{x.time}</td><td><span className={`review-status ${x.status==='待复核'?'pending':''}`}>{x.status}</span></td><td><div className="row-actions"><button title="查看详情" onClick={()=>alert(`样本：${x.id}\n位置：${x.zone}\n类型：${x.type}\n当前为演示样本，真实版本将展示原始帧和标注工具。`)}><Eye size={15}/></button><button title="确认" onClick={()=>mark(x.id,'已确认')}><Check size={15}/></button><button title="标记" onClick={()=>mark(x.id,'已标记')}><Flag size={15}/></button></div></td></tr>)}</tbody></table>{filtered.length===0&&<div className="empty-state">暂无符合条件的样本</div>}</div>
    </Panel>
    <div className="review-tip"><Eye size={16}/><div><b>人工复核闭环</b><p>正式版本建议保存原始视频帧、模型预测框、人工修正框、修正类别和操作人，形成可追溯的数据集，后续用于模型迭代。</p></div></div>
  </div>
}