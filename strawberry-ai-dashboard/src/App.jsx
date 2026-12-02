
import { useState } from 'react'

import Sidebar from './components/Sidebar'
import Topbar from './components/Topbar'
import { BackendHealthProvider } from './hooks/BackendHealth'
import Login from './pages/Login'
import AdminDashboard from './pages/AdminDashboard'

import Overview from './pages/Overview'
import Detection from './pages/Detection'
import Yield from './pages/Yield'
import Heatmap from './pages/Heatmap'
import Review from './pages/Review'

const pages = {
  overview: Overview,
  detection: Detection,
  yield: Yield,
  heatmap: Heatmap,
  review: Review,
}

export default function App() {
  const [user, setUser] = useState(null)
  const [page, setPage] = useState('overview')

  // 未登录：显示登录页面
  if (!user) {
    return (
      <Login
        onLogin={(username) => {
          // 临时测试角色，正式版本将由后端验证并返回
          const role =
            username === 'admin'
              ? 'super_admin'
              : username === 'operator01'
              ? 'operator'
              : 'researcher'

          setUser({ username, role })
        }}
      />
    )
  }

  // 超级管理员：进入独立管理后台
  if (user.role === 'super_admin') {
    return (
      <AdminDashboard
        onLogout={() => {
          setUser(null)
          setPage('overview')
        }}
      />
    )
  }

  // 研究人员和普通操作人员：进入业务系统
  const Page = pages[page]

  return (
    <BackendHealthProvider>
      <div className="app-shell">
        <Sidebar page={page} setPage={setPage} />

        <main className="main-area">
          <Topbar page={page} />
          <div style={{ padding: '8px 24px', color: '#8B9BAD', fontSize: '12px' }}>
            当前账号：{user.username}　
            角色：{user.role === 'researcher' ? '研究人员' : '普通操作人员'}
            <button
              onClick={() => setUser(null)}
              style={{
                marginLeft: '15px',
                background: 'transparent',
                border: '1px solid #526477',
                color: 'inherit',
                borderRadius: '5px',
                padding: '4px 10px',
                cursor: 'pointer',
              }}
            >
              退出登录
            </button>
          </div>
          <Page />
        </main>
      </div>
    </BackendHealthProvider>
  )
}
