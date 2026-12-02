import { useState } from 'react'
import { LockKeyhole, User, Sprout, ShieldCheck } from 'lucide-react'

export default function Login({ onLogin }) {
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')

  function handleSubmit(e) {
    e.preventDefault()

    if (!username.trim() || !password.trim()) {
      alert('请输入账号和密码')
      return
    }

    // 当前仅用于前端界面联调，不代表真实身份验证
    onLogin?.(username.trim())
  }

  return (
    <div style={styles.page}>
      <div style={styles.background} />

      <div style={styles.card}>
        <div style={styles.logo}>
          <Sprout size={34} color="#65D6A0" />
        </div>

        <h1 style={styles.title}>草莓智能监测平台</h1>
        <p style={styles.subtitle}>
          Strawberry AI Monitoring System
        </p >

        <div style={styles.divider} />

        <h2 style={styles.welcome}>欢迎登录</h2>
        <p style={styles.tip}>请输入管理员分配的账号信息</p >

        <form onSubmit={handleSubmit}>
          <label style={styles.label}>用户账号</label>
          <div style={styles.inputBox}>
            <User size={18} color="#8B9BAD" />
            <input
              style={styles.input}
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              placeholder="请输入账号"
              autoComplete="username"
            />
          </div>

          <label style={styles.label}>登录密码</label>
          <div style={styles.inputBox}>
            <LockKeyhole size={18} color="#8B9BAD" />
            <input
              style={styles.input}
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="请输入密码"
              autoComplete="current-password"
            />
          </div>

          <button type="submit" style={styles.button}>
            登 录
          </button>
        </form>

        <div style={styles.notice}>
          <ShieldCheck size={16} color="#65D6A0" />
          <span>账号由系统管理员统一创建和分配</span>
        </div>

        <p style={styles.footer}>
          Strawberry Plant Factory · AI Platform
        </p >
      </div>
    </div>
  )
}

const styles = {
  page: {
    minHeight: '100vh',
    background: '#071321',
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    padding: '24px',
    position: 'relative',
    overflow: 'hidden',
    fontFamily: 'Arial, sans-serif',
    color: '#E8F0F8',
  },
  background: {
    position: 'absolute',
    width: '600px',
    height: '600px',
    borderRadius: '50%',
    background: 'radial-gradient(circle, rgba(35,130,100,0.18), transparent 70%)',
    top: '-180px',
    right: '-100px',
    pointerEvents: 'none',
  },
  card: {
    width: '100%',
    maxWidth: '420px',
    padding: '42px 36px',
    background: 'rgba(17, 35, 53, 0.94)',
    border: '1px solid rgba(130, 170, 190, 0.2)',
    borderRadius: '18px',
    boxShadow: '0 25px 80px rgba(0,0,0,0.35)',
    position: 'relative',
    zIndex: 1,
  },
  logo: {
    width: '62px',
    height: '62px',
    borderRadius: '16px',
    background: 'rgba(72, 190, 140, 0.12)',
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    margin: '0 auto 20px',
  },
  title: {
    fontSize: '24px',
    textAlign: 'center',
    margin: '0 0 8px',
    letterSpacing: '1px',
  },
  subtitle: {
    textAlign: 'center',
    fontSize: '11px',
    color: '#8B9BAD',
    letterSpacing: '1.5px',
  },
  divider: {
    height: '1px',
    background: 'rgba(150,180,200,0.15)',
    margin: '28px 0',
  },
  welcome: {
    fontSize: '21px',
    margin: '0 0 8px',
  },
  tip: {
    fontSize: '13px',
    color: '#8B9BAD',
    marginBottom: '26px',
  },
  label: {
    display: 'block',
    fontSize: '13px',
    color: '#C5D1DD',
    marginBottom: '9px',
    marginTop: '18px',
  },
  inputBox: {
    display: 'flex',
    alignItems: 'center',
    gap: '12px',
    padding: '0 14px',
    height: '48px',
    background: '#0B1A29',
    border: '1px solid #294052',
    borderRadius: '8px',
  },
  input: {
    width: '100%',
    border: 'none',
    outline: 'none',
    background: 'transparent',
    color: '#FFFFFF',
    fontSize: '14px',
  },
  button: {
    width: '100%',
    height: '48px',
    marginTop: '30px',
    border: 'none',
    borderRadius: '8px',
    background: 'linear-gradient(90deg, #238D70, #39B98A)',
    color: '#FFFFFF',
    fontSize: '15px',
    fontWeight: 'bold',
    cursor: 'pointer',
  },
  notice: {
    display: 'flex',
    justifyContent: 'center',
    alignItems: 'center',
    gap: '8px',
    marginTop: '24px',
    color: '#A7B8C7',
    fontSize: '12px',
  },
  footer: {
    textAlign: 'center',
    fontSize: '10px',
    color: '#617487',
    marginTop: '30px',
    letterSpacing: '1px',
  },
}
