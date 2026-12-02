
import { useState } from 'react'
import {
  LockKeyhole,
  User,
  Sprout,
  ShieldCheck,
  ArrowUpRight
} from 'lucide-react'

import greenhouseImage from './assets/login-greenhouse.png'

export default function Login({ onLogin }) {
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')

  function handleSubmit(e) {
    e.preventDefault()

    if (!username.trim() || !password.trim()) {
      alert('请输入账号和密码')
      return
    }

    // 保留原来的登录调用逻辑
    onLogin?.(username.trim())
  }

  return (
    <main className="login-page">

      {/* 左侧温室主视觉 */}
      <section className="login-visual">
        <img
          src={greenhouseImage}
          alt="草莓植物工厂温室"
          className="login-photo"
        />

        <div className="visual-overlay" />

        <div className="visual-brand">
          <div className="brand-icon">
            <Sprout size={26} />
          </div>
          <div>
            <strong>STRAWBERRY AI</strong>
            <small>SMART FARMING SYSTEM</small>
          </div>
        </div>

        <div className="visual-content">
          <div className="visual-tag">
            <span /> SMART GREENHOUSE · AI VISION
          </div>

          <h1>
            让每一颗草莓，
            <br />
            都被精准看见。
          </h1>

          <p>
            融合机器视觉与智能分析，连接温室种植现场，
            <br />
            让生长状态可感知，让产量预测有依据。
          </p >

          <div className="visual-tags">
            <span>智能视觉识别</span>
            <span>生长状态监测</span>
            <span>产量趋势预测</span>
          </div>
        </div>

        <div className="visual-footer">
          <span>PRECISION AGRICULTURE</span>
          <span>草莓植物工厂 · AI 智能平台</span>
        </div>
      </section>

      {/* 右侧登录区域 */}
      <section className="login-panel">
        <div className="login-card">

          <div className="login-logo">
            <Sprout size={30} />
          </div>

          <div className="form-heading">
            <span className="form-eyebrow">WELCOME BACK</span>
            <h2>欢迎登录</h2>
            <p>登录草莓智能监测平台，进入工作空间</p >
          </div>

          <form onSubmit={handleSubmit}>

            <label htmlFor="login-username">
              用户账号
            </label>

            <div className="login-input">
              <User size={18} />
              <input
                id="login-username"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                placeholder="请输入管理员分配的账号"
                autoComplete="username"
              />
            </div>

            <label htmlFor="login-password">
              登录密码
            </label>

            <div className="login-input">
              <LockKeyhole size={18} />
              <input
                id="login-password"
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="请输入登录密码"
                autoComplete="current-password"
              />
            </div>

            <button type="submit" className="login-button">
              <span>登 录</span>
              <ArrowUpRight size={18} />
            </button>

          </form>

          <div className="login-notice">
            <ShieldCheck size={17} />
            <span>账号由系统管理员统一创建和分配</span>
          </div>

          <div className="login-divider" />

          <p className="login-footer">
            Strawberry Plant Factory · AI Platform
          </p >

          <p className="login-footer-sub">
            让农业生产更智能，让每一次判断更精准
          </p >

        </div>
      </section>

      <style>{`
        * {
          box-sizing: border-box;
        }

        .login-page {
          min-height: 100vh;
          width: 100%;
          display: grid;
          grid-template-columns: 1.12fr 0.88fr;
          background: #F7F8F4;
          color: #203B2B;
          font-family: Arial, "Microsoft YaHei", sans-serif;
        }

        .login-visual {
          position: relative;
          min-height: 100vh;
          overflow: hidden;
          background: #244B35;
          color: white;
        }

        .login-photo {
          position: absolute;
          inset: 0;
          width: 100%;
          height: 100%;
          object-fit: cover;
        }

        .visual-overlay {
          position: absolute;
          inset: 0;
          background:
            linear-gradient(
              180deg,
              rgba(10,35,23,0.22),
              rgba(10,35,23,0.12) 35%,
              rgba(10,31,21,0.82)
            );
        }

        .visual-brand {
          position: absolute;
          top: 42px;
          left: 45px;
          display: flex;
          align-items: center;
          gap: 12px;
          z-index: 2;
        }

        .brand-icon {
          width: 46px;
          height: 46px;
          display: grid;
          place-items: center;
          border-radius: 14px;
          background: rgba(255,255,255,0.2);
        }

        .visual-brand strong {
          display: block;
          font-size: 15px;
          letter-spacing: 2px;
        }

        .visual-brand small {
          display: block;
          margin-top: 5px;
          font-size: 9px;
          letter-spacing: 2px;
        }

        .visual-content {
          position: absolute;
          left: 8%;
          right: 7%;
          bottom: 15%;
          z-index: 2;
        }

        .visual-tag {
          font-size: 11px;
          letter-spacing: 2px;
          font-weight: bold;
        }

        .visual-tag span {
          display: inline-block;
          width: 7px;
          height: 7px;
          margin-right: 7px;
          border-radius: 50%;
          background: #9DE2A9;
        }

        .visual-content h1 {
          margin: 22px 0 15px;
          font-size: clamp(34px, 4vw, 56px);
          line-height: 1.35;
          font-weight: 800;
        }

        .visual-content p {
          font-size: 14px;
          line-height: 2;
          color: rgba(255,255,255,0.88);
        }

        .visual-tags {
          display: flex;
          flex-wrap: wrap;
          gap: 9px;
          margin-top: 24px;
        }

        .visual-tags span {
          padding: 8px 13px;
          border: 1px solid rgba(255,255,255,0.4);
          border-radius: 20px;
          background: rgba(255,255,255,0.13);
          font-size: 11px;
        }

        .visual-footer {
          position: absolute;
          left: 45px;
          right: 45px;
          bottom: 28px;
          display: flex;
          justify-content: space-between;
          gap: 10px;
          font-size: 9px;
          letter-spacing: 1px;
          color: rgba(255,255,255,0.75);
          z-index: 2;
        }

        .login-panel {
          min-height: 100vh;
          display: flex;
          justify-content: center;
          align-items: center;
          padding: 50px 9%;
          background:
            radial-gradient(
              circle at 85% 12%,
              rgba(210,230,207,0.35),
              transparent 32%
            ),
            #F7F8F4;
        }

        .login-card {
          width: 100%;
          max-width: 430px;
        }

        .login-logo {
          width: 56px;
          height: 56px;
          display: grid;
          place-items: center;
          margin-bottom: 34px;
          border-radius: 16px;
          background: #347C55;
          color: white;
        }

        .form-eyebrow {
          color: #6C9678;
          font-size: 10px;
          font-weight: bold;
          letter-spacing: 2.5px;
        }

        .form-heading h2 {
          margin: 12px 0;
          color: #203B2B;
          font-size: 31px;
        }

        .form-heading p {
          margin-bottom: 35px;
          color: #829087;
          font-size: 13px;
        }

        .login-card label {
          display: block;
          margin: 20px 0 9px;
          color: #425B4A;
          font-size: 13px;
          font-weight: bold;
        }

        .login-input {
          height: 54px;
          display: flex;
          align-items: center;
          gap: 12px;
          padding: 0 16px;
          border: 1px solid #DCE5DA;
          border-radius: 10px;
          background: white;
          color: #789080;
        }

        .login-input:focus-within {
          border-color: #48A66D;
          box-shadow: 0 0 0 3px rgba(72,166,109,0.1);
        }

        .login-input input {
          width: 100%;
          height: 100%;
          border: none;
          outline: none;
          background: transparent;
          color: #203B2B;
          font-size: 14px;
        }

        .login-button {
          width: 100%;
          height: 54px;
          display: flex;
          align-items: center;
          justify-content: center;
          gap: 10px;
          margin-top: 31px;
          border: none;
          border-radius: 10px;
          background: linear-gradient(100deg, #347B52, #48A66D);
          color: white;
          font-size: 15px;
          font-weight: bold;
          letter-spacing: 3px;
          cursor: pointer;
          box-shadow: 0 9px 20px rgba(52,123,82,0.19);
        }

        .login-button:hover {
          filter: brightness(1.06);
        }

        .login-notice {
          display: flex;
          justify-content: center;
          align-items: center;
          gap: 8px;
          margin-top: 27px;
          color: #7C8D80;
          font-size: 12px;
        }

        .login-notice svg {
          color: #39835E;
        }

        .login-divider {
          height: 1px;
          margin-top: 37px;
          background: #E2E9E0;
        }

        .login-footer {
          margin-top: 22px;
          text-align: center;
          color: #829487;
          font-size: 10px;
          letter-spacing: 1px;
        }

        .login-footer-sub {
          text-align: center;
          color: #A2ADA3;
          font-size: 11px;
        }

        @media (max-width: 850px) {
          .login-page {
            grid-template-columns: 1fr;
          }

          .login-visual {
            min-height: 330px;
          }

          .visual-content {
            bottom: 35px;
          }

          .visual-content h1 {
            font-size: 32px;
          }

          .visual-content p,
          .visual-footer {
            display: none;
          }

          .visual-brand {
            top: 22px;
            left: 24px;
          }

          .login-panel {
            min-height: auto;
            padding: 45px 24px;
          }
        }
      `}</style>
    </main>
  )
}
