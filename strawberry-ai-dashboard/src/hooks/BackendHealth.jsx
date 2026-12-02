import { createContext, useContext, useEffect, useMemo, useState } from 'react'
import { getHealth } from '../api/strawberryApi'

// status=ok 表示可推理，starting 表示模型仍在加载；离线时缩短轮询间隔以便尽快恢复
const ONLINE_POLL_MS = 15000
const OFFLINE_POLL_MS = 5000

const initial = {
  phase: 'unknown', // unknown | online | starting | offline
  online: false,
  status: '',
  modelVersion: '',
  device: '',
  checkedAt: null,
  error: '',
}

const BackendHealthContext = createContext(initial)

export function BackendHealthProvider({ children }) {
  const [health, setHealth] = useState(initial)

  useEffect(() => {
    let disposed = false
    let timer
    let controller

    const poll = async () => {
      controller = new AbortController()
      let delay = OFFLINE_POLL_MS
      try {
        const payload = await getHealth(controller.signal)
        if (disposed) return
        const status = payload?.status ?? 'ok'
        setHealth({
          phase: status === 'ok' ? 'online' : 'starting',
          online: true,
          status,
          modelVersion: payload?.modelVersion ?? '',
          device: payload?.device ?? '',
          checkedAt: Date.now(),
          error: '',
        })
        delay = ONLINE_POLL_MS
      } catch (error) {
        if (disposed || error?.name === 'AbortError') return
        setHealth(prev => ({
          ...prev,
          phase: 'offline',
          online: false,
          checkedAt: Date.now(),
          error: error?.message ?? '算法服务未连接',
        }))
      }
      if (!disposed) timer = setTimeout(poll, delay)
    }

    poll()
    return () => {
      disposed = true
      clearTimeout(timer)
      controller?.abort()
    }
  }, [])

  const value = useMemo(() => health, [health])
  return <BackendHealthContext.Provider value={value}>{children}</BackendHealthContext.Provider>
}

export function useBackendHealth() {
  return useContext(BackendHealthContext)
}
