
import { useState } from 'react'
import {
  ShieldCheck, Users, Shield, Sprout, Camera,
  BrainCircuit, ClipboardList, LogOut, Search,
  Bell, Activity, Server, Plus
} from 'lucide-react'

const menuItems = [
  { id: 'users', name: '用户管理', icon: Users },
  { id: 'roles', name: '角色与权限', icon: Shield },
  { id: 'greenhouse', name: '大棚管理', icon: Sprout },
  { id: 'devices', name: '设备管理', icon: Camera },
  { id: 'models', name: 'AI模型管理', icon: BrainCircuit },
  { id: 'logs', name: '系统日志', icon: ClipboardList },
]

const mockData = {
  users: [
    ['admin', '超级管理员', '正常', '2026-12-02'],
    ['researcher01', '研究人员', '正常', '2026-12-02'],
    ['operator01', '普通操作人员', '正常', '2026-12-01'],
  ],
  roles: [
    ['超级管理员', '全部系统权限', '1'],
    ['研究人员', '识别、预测、数据分析', '3'],
    ['普通操作人员', '视频上传、巡检、复核', '5'],
  ],
  greenhouse: [
    ['GH-001', '一号草莓大棚', '红颜草莓', '运行中'],
    ['GH-002', '二号草莓大棚', '章姬草莓', '运行中'],
    ['GH-003', '三号草莓大棚', '红颜草莓', '待接入'],
  ],
  devices: [
    ['CAM-001', '一号棚摄像头', '摄像头', '在线'],
    ['ROBOT-001', '巡检机器人01', '巡检机器人', '在线'],
    ['CAM-002', '二号棚摄像头', '摄像头', '离线'],
  ],
  models: [
    ['YOLO-Strawberry-v1', '草莓果实检测', '待接入', '—'],
    ['YOLO-Strawberry-v2', '草莓成熟度分类', '待接入', '—'],
  ],
  logs: [
    ['2026-12-02 09:30', 'admin', '登录系统', '成功'],
    ['2026-12-02 10:15', 'researcher01', '查看识别任务', '成功'],
    ['2026-12-02 11:20', 'operator01', '提交人工复核', '成功'],
  ],
}

const titles = {
  users: '用户管理',
  roles: '角色与权限管理',
  greenhouse: '大棚管理',
  devices: '设备管理',
  models: 'AI模型管理',
  logs: '系统日志',
}

const descriptions = {
  users: '创建、查看和管理系统用户账号。',
  roles: '配置超级管理员、研究人员和普通操作人员的权限。',
  greenhouse: '维护草莓种植大棚、品种和种植区域信息。',
  devices: '管理摄像头、巡检机器人及视频采集设备。',
  models: '查看和管理草莓识别模型及其部署状态。',
  logs: '记录用户登录和系统操作行为。',
}

export default function AdminDashboard({ onLogout }) {
  const [active, setActive] = useState('users')
  const [keyword, setKeyword] = useState('')

  const currentMenu = menuItems.find(item => item.id === active)
  const Icon = currentMenu.icon
  const rows = mockData[active] || []

  const filteredRows = rows.filter(row =>
    row.join(' ').toLowerCase().includes(keyword.toLowerCase())
  )

  return (
    <div style={s.layout}>
      <aside style={s.sidebar}>
        <div style={s.brand}>
          <ShieldCheck size={27} color="#55D6A0" />
          <div>
            <strong>STRAWBERRY AI</strong>
            <small>管理控制中心</small>
          </div>
        </div>

        <div style={s.menuTitle}>管理功能</div>

        {menuItems.map(item => {
          const ItemIcon = item.icon
          const selected = active === item.id

          return (
            <button
              key={item.id}
              onClick={() => {
                setActive(item.id)
                setKeyword('')
              }}
              style={{
                ...s.menuButton,
                ...(selected ? s.menuSelected : {}),
              }}
            >
              <ItemIcon size={18} />
              <span>{item.name}</span>
            </button>
          )
        })}

        <div style={s.sidebarBottom}>
          <div style={s.adminInfo}>
            <ShieldCheck size={19} color="#55D6A0" />
            <div>
              <strong>超级管理员</strong>
              <small>admin</small>
            </div>
          </div>

          <button style={s.logout} onClick={onLogout}>
            <LogOut size={17} />
            退出登录
          </button>
        </div>
      </aside>

      <main style={s.main}>
        <header style={s.topbar}>
          <div>
            <div style={s.breadcrumb}>系统管理 / {titles[active]}</div>
            <h2 style={s.pageTitle}>{titles[active]}</h2>
          </div>
          <div style={s.topRight}>
            <span style={s.online}>
              <Activity size={15} /> 系统运行中
            </span>
            <Bell size={19} color="#91A5B8" />
          </div>
        </header>

        <section style={s.content}>
          <div style={s.welcome}>
            <div>
              <h2>管理员控制台</h2>
              <p>管理草莓植物工厂智能监测平台的用户、设备与业务资源。</p >
            </div>
            <ShieldCheck size={34} color="#55D6A0" />
          </div>

          <div style={s.stats}>
            {[
              { label: '系统用户', value: '3', icon: Users },
              { label: '种植大棚', value: '3', icon: Sprout },
              { label: '监测设备', value: '3', icon: Camera },
              { label: '在线设备', value: '2', icon: Server },
            ].map(item => {
              const StatIcon = item.icon
              return (
                <div key={item.label} style={s.statCard}>
                  <div style={s.statTop}>
                    <span>{item.label}</span>
                    <StatIcon size={19} color="#55D6A0" />
                  </div>
                  <strong>{item.value}</strong>
                </div>
              )
            })}
          </div>

          <div style={s.panel}>
            <div style={s.panelHeader}>
              <div>
                <h3>
                  <Icon size={19} color="#55D6A0" />
                  {titles[active]}
                </h3>
                <p>{descriptions[active]}</p >
              </div>

              <button style={s.addButton} onClick={() =>
                alert('当前是前端演示版，新增功能将在后续接入后端。')
              }>
                <Plus size={16} /> 新增
              </button>
            </div>

            <div style={s.toolbar}>
              <div style={s.searchBox}>
                <Search size={17} color="#8296A9" />
                <input
                  value={keyword}
                  onChange={e => setKeyword(e.target.value)}
                  placeholder="搜索当前列表..."
                  style={s.searchInput}
                />
              </div>
              <span style={s.count}>共 {filteredRows.length} 条记录</span>
            </div>

            <div style={{ overflowX: 'auto' }}>
              <table style={s.table}>
                <thead>
                  <tr>
                    {(
                      active === 'users'
                        ? ['账号', '角色', '状态', '最近活动']
                        : active === 'roles'
                        ? ['角色名称', '权限范围', '用户数量']
                        : active === 'greenhouse'
                        ? ['大棚编号', '大棚名称', '草莓品种', '状态']
                        : active === 'devices'
                        ? ['设备编号', '设备名称', '设备类型', '状态']
                        : active === 'models'
                        ? ['模型名称', '模型用途', '部署状态', '准确率']
                        : ['时间', '操作用户', '操作内容', '结果']
                    ).map(head => <th key={head}>{head}</th>)}
                  </tr>
                </thead>
                <tbody>
                  {filteredRows.map((row, index) => (
                    <tr key={index}>
                      {row.map((cell, i) => (
                        <td key={i}>
                          {(cell === '正常' || cell === '在线' || cell === '成功')
                            ? <span style={s.good}>{cell}</span>
                            : (cell === '离线' || cell === '待接入')
                            ? <span style={s.warning}>{cell}</span>
                            : cell}
                        </td>
                      ))}
                    </tr>
                  ))}
                  {filteredRows.length === 0 && (
                    <tr>
                      <td colSpan={4} style={s.empty}>没有找到匹配记录</td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>

          <div style={s.footer}>
            Strawberry AI Platform · Administrator Console
          </div>
        </section>
      </main>
    </div>
  )
}

const s = {
  layout: {
    minHeight: '100vh',
    display: 'flex',
    background: '#091522',
    color: '#E5EDF5',
    fontFamily: 'Arial, sans-serif',
  },
  sidebar: {
    width: '245px',
    flexShrink: 0,
    background: '#101F2E',
    borderRight: '1px solid #25394A',
    padding: '25px 16px',
    display: 'flex',
    flexDirection: 'column',
  },
  brand: {
    display: 'flex',
    alignItems: 'center',
    gap: '12px',
    padding: '0 8px 30px',
  },
  menuTitle: {
    color: '#6F8498',
    fontSize: '12px',
    margin: '10px 10px 13px',
  },
  menuButton: {
    display: 'flex',
    alignItems: 'center',
    gap: '12px',
    width: '100%',
    padding: '13px 12px',
    marginBottom: '5px',
    border: 'none',
    borderRadius: '8px',
    color: '#9FB1C1',
    background: 'transparent',
    textAlign: 'left',
    cursor: 'pointer',
    fontSize: '14px',
  },
  menuSelected: {
    color: '#62D6A3',
    background: 'rgba(67,190,135,0.13)',
  },
  sidebarBottom: { marginTop: 'auto' },
  adminInfo: {
    display: 'flex',
    alignItems: 'center',
    gap: '10px',
    padding: '16px 8px',
    borderTop: '1px solid #25394A',
  },
  logout: {
    display: 'flex',
    alignItems: 'center',
    gap: '9px',
    width: '100%',
    padding: '12px',
    background: 'transparent',
    border: '1px solid #35495A',
    borderRadius: '8px',
    color: '#D3DEE8',
    cursor: 'pointer',
  },
  main: { flex: 1, minWidth: 0 },
  topbar: {
    height: '80px',
    borderBottom: '1px solid #25394A',
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'space-between',
    padding: '0 32px',
  },
  breadcrumb: { fontSize: '12px', color: '#8296A9' },
  pageTitle: { fontSize: '20px', margin: '5px 0 0' },
  topRight: { display: 'flex', alignItems: 'center', gap: '22px' },
  online: {
    display: 'flex',
    alignItems: 'center',
    gap: '7px',
    fontSize: '12px',
    color: '#62D6A3',
  },
  content: { padding: '28px 32px', maxWidth: '1400px', margin: 'auto' },
  welcome: {
    display: 'flex',
    justifyContent: 'space-between',
    alignItems: 'center',
    padding: '22px 25px',
    background: 'linear-gradient(110deg,#142F3D,#153B39)',
    border: '1px solid #285347',
    borderRadius: '12px',
  },
  stats: {
    display: 'grid',
    gridTemplateColumns: 'repeat(auto-fit,minmax(160px,1fr))',
    gap: '15px',
    margin: '22px 0',
  },
  statCard: {
    padding: '19px',
    background: '#122333',
    border: '1px solid #263D50',
    borderRadius: '10px',
  },
  statTop: {
    display: 'flex',
    justifyContent: 'space-between',
    color: '#9FB1C1',
    fontSize: '13px',
  },
  panel: {
    background: '#122333',
    border: '1px solid #263D50',
    borderRadius: '12px',
    padding: '22px',
  },
  panelHeader: {
    display: 'flex',
    justifyContent: 'space-between',
    alignItems: 'center',
    gap: '15px',
  },
  toolbar: {
    display: 'flex',
    justifyContent: 'space-between',
    alignItems: 'center',
    margin: '22px 0 12px',
  },
  searchBox: {
    display: 'flex',
    alignItems: 'center',
    gap: '9px',
    padding: '9px 12px',
    background: '#0B1A28',
    border: '1px solid #30485B',
    borderRadius: '7px',
    width: '270px',
  },
  searchInput: {
    background: 'transparent',
    border: 'none',
    outline: 'none',
    color: 'white',
    width: '100%',
  },
  addButton: {
    display: 'flex',
    gap: '7px',
    alignItems: 'center',
    padding: '10px 14px',
    background: '#238D70',
    color: 'white',
    border: 'none',
    borderRadius: '7px',
    cursor: 'pointer',
  },
  table: {
    width: '100%',
    borderCollapse: 'collapse',
    textAlign: 'left',
    fontSize: '13px',
  },
  good: {
    color: '#62D6A3',
    background: 'rgba(67,190,135,0.12)',
    padding: '5px 9px',
    borderRadius: '5px',
  },
  warning: {
    color: '#EAB96B',
    background: 'rgba(234,185,107,0.12)',
    padding: '5px 9px',
    borderRadius: '5px',
  },
  empty: { textAlign: 'center', color: '#8296A9', padding: '25px' },
  footer: {
    textAlign: 'center',
    color: '#617487',
    fontSize: '11px',
    padding: '25px',
  },
}
