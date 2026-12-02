import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { AlertTriangle, CircleDot, FileVideo2, Pause, Play, RefreshCw, RotateCcw, Scan, Upload } from 'lucide-react'
import Panel from '../components/Panel'
import { useBackendHealth } from '../hooks/BackendHealth'
import { apiConfig, evalVideo, newTaskId, newTraceId } from '../api/strawberryApi'

// 后端只接受这些扩展名（见 webtask/video.py）与默认 200MB 上限
const VIDEO_EXT = /\.(mp4|avi|mov|mkv|webm|m4v)$/i
const MAX_SIZE_MB = 200
const SAMPLE_FPS = 5
const MAX_FRAMES = 150

// 后端目标类别：RP 成熟果 / UR 未成熟果 / PD 果梗
const CLASS_STYLE = {
  RP: { tone: 'ripe', label: '成熟果' },
  UR: { tone: 'green', label: '未成熟果' },
  PD: { tone: 'turn', label: '果梗' },
}
const UNKNOWN_STYLE = { tone: 'turn', label: '未分类' }

// 未导入视频时用于展示检测框样式的示例框（非识别结果）
const demoBoxes = [
  { x: 14, y: 20, w: 13, h: 19, type: '成熟果', tone: 'ripe', conf: '示例' },
  { x: 43, y: 12, w: 12, h: 17, type: '未成熟果', tone: 'green', conf: '示例' },
  { x: 67, y: 32, w: 14, h: 20, type: '果梗', tone: 'turn', conf: '示例' },
  { x: 31, y: 57, w: 11, h: 16, type: '成熟果', tone: 'ripe', conf: '示例' },
  { x: 77, y: 68, w: 12, h: 17, type: '未成熟果', tone: 'green', conf: '示例' },
]

function formatTime(seconds) {
  if (!Number.isFinite(seconds) || seconds < 0) return '00:00'
  const total = Math.floor(seconds)
  return `${String(Math.floor(total / 60)).padStart(2, '0')}:${String(total % 60).padStart(2, '0')}`
}

export default function Detection() {
  const health = useBackendHealth()

  const [file, setFile] = useState(null)
  const [videoUrl, setVideoUrl] = useState('')
  const [fileName, setFileName] = useState('')
  const [playing, setPlaying] = useState(false)
  const [showBoxes, setShowBoxes] = useState(true)
  const [currentTime, setCurrentTime] = useState(0)
  const [duration, setDuration] = useState(0)
  const [stageSize, setStageSize] = useState({ width: 0, height: 0 })

  const [analysis, setAnalysis] = useState(null)
  const [phase, setPhase] = useState('idle') // idle | ready | analyzing | success | error
  const [message, setMessage] = useState('')
  const [unreachable, setUnreachable] = useState(false)
  const [elapsed, setElapsed] = useState(0)

  const videoRef = useRef(null)
  const stageRef = useRef(null)
  const controllerRef = useRef(null)

  useEffect(() => () => { if (videoUrl) URL.revokeObjectURL(videoUrl) }, [videoUrl])
  useEffect(() => () => controllerRef.current?.abort(), [])

  // object-fit: contain 会产生留白，检测框必须按实际画面尺寸等比映射
  useEffect(() => {
    const measure = () => {
      const el = stageRef.current
      if (el) setStageSize({ width: el.clientWidth, height: el.clientHeight })
    }
    measure()
    window.addEventListener('resize', measure)
    return () => window.removeEventListener('resize', measure)
  }, [])

  useEffect(() => {
    if (phase !== 'analyzing') return undefined
    const timer = setInterval(() => setElapsed((v) => v + 0.25), 250)
    return () => clearInterval(timer)
  }, [phase])

  const runAnalysis = useCallback(async (targetFile) => {
    if (!targetFile) return
    controllerRef.current?.abort()
    const controller = new AbortController()
    controllerRef.current = controller

    setPhase('analyzing')
    setMessage('')
    setUnreachable(false)
    setElapsed(0)
    setAnalysis(null)

    try {
      const result = await evalVideo(
        {
          file: targetFile,
          traceId: newTraceId('video'),
          taskId: newTaskId(),
          apiConfigId: apiConfig.apiConfigId,
          sampleFps: SAMPLE_FPS,
          maxFrames: MAX_FRAMES,
          includeTargets: true,
          tracking: true,
        },
        controller.signal,
      )

      if (!result) throw new Error('算法服务未返回识别结果')
      setAnalysis(result)

      if (result.resultStatus === 'FAILED') {
        setPhase('error')
        setMessage(`识别失败：${result.errorCode ?? ''} ${result.errorMsg ?? ''}`.trim())
        return
      }
      setPhase('success')
    } catch (error) {
      if (error?.name === 'AbortError') {
        setPhase(targetFile ? 'ready' : 'idle')
        return
      }
      setPhase('error')
      setUnreachable(Boolean(error?.unreachable))
      setMessage(error?.message || '识别失败，请稍后重试')
    }
  }, [])

  const onUpload = (event) => {
    const picked = event.target.files?.[0]
    event.target.value = ''
    if (!picked) return

    if (!VIDEO_EXT.test(picked.name)) {
      setPhase('error')
      setUnreachable(false)
      setMessage('仅支持 MP4 / AVI / MOV / MKV / WebM / M4V 视频文件')
      return
    }
    if (picked.size > MAX_SIZE_MB * 1024 * 1024) {
      setPhase('error')
      setUnreachable(false)
      setMessage(`视频体积 ${(picked.size / 1024 / 1024).toFixed(1)}MB 超过 ${MAX_SIZE_MB}MB 上限，请先压缩或切分`)
      return
    }

    if (videoUrl) URL.revokeObjectURL(videoUrl)
    setFile(picked)
    setVideoUrl(URL.createObjectURL(picked))
    setFileName(picked.name)
    setPlaying(false)
    setCurrentTime(0)
    setDuration(0)
    setPhase('ready')
    setMessage('')
    runAnalysis(picked)
  }

  const togglePlay = async () => {
    if (!videoUrl) { setPlaying((v) => !v); return }
    if (videoRef.current?.paused) {
      try {
        await videoRef.current.play()
        setPlaying(true)
      } catch {
        setPlaying(false)
      }
    } else {
      videoRef.current?.pause()
      setPlaying(false)
    }
  }

  const result = analysis?.resultStatus === 'SUCCESS' ? analysis : null
  const stats = result?.summary ?? null
  const tracking = stats?.tracking ?? null
  const frames = result?.frames ?? null

  const fruitTotal = tracking ? tracking.uniqueFruits : stats ? stats.ripeDetections + stats.unripeDetections : null
  const ripeCount = tracking ? tracking.uniqueRipe : stats?.ripeDetections ?? null
  const unripeCount = tracking ? tracking.uniqueUnripe : stats?.unripeDetections ?? null
  const stemCount = tracking ? tracking.uniqueStems : stats?.stemDetections ?? null

  const avgConfidence = useMemo(() => {
    if (!frames?.length) return null
    let sum = 0
    let count = 0
    for (const frame of frames) {
      for (const target of frame.targets ?? []) {
        sum += target.confidence ?? 0
        count += 1
      }
    }
    return count ? (sum / count) * 100 : null
  }, [frames])

  const fit = useMemo(() => {
    const width = result?.video?.width
    const height = result?.video?.height
    if (!width || !height || !stageSize.width || !stageSize.height) return null
    const scale = Math.min(stageSize.width / width, stageSize.height / height)
    return {
      scale,
      offsetX: (stageSize.width - width * scale) / 2,
      offsetY: (stageSize.height - height * scale) / 2,
    }
  }, [result, stageSize])

  const boxes = useMemo(() => {
    if (!showBoxes) return []

    if (result && fit && frames?.length) {
      const targetMs = currentTime * 1000
      const sampleFps = result.video?.sampleFps || SAMPLE_FPS
      let nearest = frames[0]
      let nearestDiff = Infinity
      for (const frame of frames) {
        const stamp = frame.timestampMs ?? (frame.frameIndex * 1000) / sampleFps
        const diff = Math.abs(stamp - targetMs)
        if (diff < nearestDiff) {
          nearestDiff = diff
          nearest = frame
        }
      }
      return (nearest.targets ?? []).slice(0, 80).map((target, index) => {
        const style = CLASS_STYLE[target.targetCode] ?? UNKNOWN_STYLE
        const trackLabel = target.trackId != null ? ` #${target.trackId}` : ''
        return {
          key: `t-${nearest.frameIndex}-${index}`,
          tone: style.tone,
          label: `${style.label} ${Math.round((target.confidence ?? 0) * 100)}%${trackLabel}`,
          style: {
            left: `${fit.offsetX + target.bbox.x * fit.scale}px`,
            top: `${fit.offsetY + target.bbox.y * fit.scale}px`,
            width: `${target.bbox.width * fit.scale}px`,
            height: `${target.bbox.height * fit.scale}px`,
          },
        }
      })
    }

    if (videoUrl) return []
    return demoBoxes.map((box, index) => ({
      key: `demo-${index}`,
      tone: box.tone,
      label: `${box.type} ${box.conf}`,
      style: { left: `${box.x}%`, top: `${box.y}%`, width: `${box.w}%`, height: `${box.h}%` },
    }))
  }, [showBoxes, result, fit, frames, currentTime, videoUrl])

  const modelStatus =
    phase === 'analyzing'
      ? `推理中 · ${health.modelVersion || result?.modelVersion || 'YOLO'}`
      : result
        ? `${health.online ? '在线' : '已返回结果'} · ${result.modelVersion}`
        : health.phase === 'offline'
          ? '未连接'
          : health.phase === 'online'
            ? `在线 · ${health.modelVersion || 'YOLO'}`
            : '探测中…'

  const progressPct = duration ? Math.min(100, (currentTime / duration) * 100) : 0

  const liveText =
    phase === 'success'
      ? '算法服务已接入'
      : phase === 'analyzing'
        ? '正在识别…'
        : phase === 'error'
          ? '识别失败'
          : '待识别'

  const tipText = (() => {
    if (phase === 'analyzing') return `正在调用算法服务进行同步推理，已用时 ${Math.round(elapsed)} 秒；视频越长耗时越久，请保持页面开启。`
    if (phase === 'error') return message
    if (phase === 'success' && stats) {
      return `识别完成：采样 ${result.video?.sampleFps ?? SAMPLE_FPS}fps、处理 ${stats.processedFrames} 帧、耗时 ${analysis.costMs}ms。叠加框为 YOLO 输出（像素坐标已按画面等比映射）。`
    }
    if (videoUrl) return '视频已就绪，等待识别结果。'
    return '尚未导入视频，画面上为检测框样式示例（非识别结果）。导入视频后将自动调用 YOLO 算法服务。'
  })()

  return <div className="page-content">
    <div className="welcome-row"><div><div className="eyebrow">COMPUTER VISION / YOLO DETECTION</div><h2>视频智能识别 <span className={`live-pill ${phase === 'success' ? 'ok' : ''}`}><i />{liveText}</span></h2><p>导入棚内视频，由 YOLOv8 算法服务输出果实检测与成熟度分类结果。</p></div><label className="primary-button upload-main"><Upload size={16}/>{videoUrl ? '重新导入' : '导入视频'}<input type="file" accept="video/mp4,video/x-msvideo,video/quicktime,video/webm,video/x-matroska" onChange={onUpload}/></label></div>
    <div className="detection-layout">
      <Panel title="视频检测窗口" extra={<span className="status-ok"><i />{result ? `${result.modelVersion} · ${health.online ? '在线' : '离线'}` : '等待识别'}</span>} className="video-panel">
        <div className="video-stage" ref={stageRef}>
          {videoUrl ? <video ref={videoRef} src={videoUrl} onPlay={() => setPlaying(true)} onPause={() => setPlaying(false)} onLoadedMetadata={e => setDuration(e.currentTarget.duration || 0)} onTimeUpdate={e => setCurrentTime(e.currentTarget.currentTime)} /> : <div className="video-placeholder"><div className="placeholder-icon"><FileVideo2 size={38}/></div><b>等待导入棚内视频</b><span>支持 MP4 / AVI / MOV / MKV / WebM / M4V</span><label className="outline-button"><Upload size={15}/>选择本地视频<input type="file" accept="video/mp4,video/x-msvideo,video/quicktime,video/webm,video/x-matroska" onChange={onUpload}/></label></div>}
          {boxes.length > 0 && <div className="detection-overlay">{boxes.map(box => <div key={box.key} className={`detect-box ${box.tone}`} style={box.style}><span>{box.label}</span></div>)}</div>}
          <div className="video-corner"><CircleDot size={10}/> {result ? `YOLO ${result.modelVersion}` : 'DEMO PREVIEW'}</div>
        </div>
        <div className="video-controls"><button className="control-button play" onClick={togglePlay}>{playing ? <Pause size={16}/> : <Play size={16}/>}</button><div className="progress-area"><div className="progress-track"><i style={{ width: `${progressPct}%` }}/></div><div className="video-meta"><span>{fileName || '尚未导入视频'}</span><span>{videoUrl ? `${formatTime(currentTime)} / ${formatTime(duration)}` : '00:00 / 00:00'}</span></div></div><button className={`control-button ${showBoxes ? 'selected' : ''}`} onClick={() => setShowBoxes(v => !v)} title="显示/隐藏检测框"><Scan size={17}/></button><button className="control-button" onClick={() => { if (videoRef.current) videoRef.current.currentTime = 0 }} title="回到开头"><RotateCcw size={16}/></button>{file && <button className={`control-button ${phase === 'analyzing' ? 'busy' : ''}`} onClick={() => runAnalysis(file)} disabled={phase === 'analyzing'} title="重新调用算法服务识别"><RefreshCw size={16}/></button>}</div>
        <div className={`video-tip ${phase === 'error' ? 'error' : ''}`}>{tipText}</div>
        {phase === 'error' && file && !unreachable && <div className="detect-notice error"><AlertTriangle size={14} /><span>未能获取识别结果，可查看算法服务日志后重试。</span><button type="button" onClick={() => runAnalysis(file)}><RefreshCw size={13} />重试</button></div>}
        {health.phase === 'offline' && phase !== 'analyzing' && <div className="detect-notice warn"><AlertTriangle size={14} /><span>算法服务未连接（127.0.0.1:8000）。请先启动 FastAPI 服务，再导入或重新识别。</span></div>}
      </Panel>
      <div className="detection-side">
        <Panel title="本次识别统计" extra={<span className="panel-extra-muted">{stats ? 'YOLO 识别结果' : '等待识别'}</span>}>
          <div className="detect-total"><b>{fruitTotal ?? '—'}</b><span>{tracking ? '果实总数（跨帧去重）' : '本次识别果实'}</span></div>
          <div className="detect-stats"><div><i className="legend-dot blue-dot"/><span>未成熟果</span><b>{unripeCount ?? '—'}</b></div><div><i className="legend-dot yellow-dot"/><span>果梗</span><b>{stemCount ?? '—'}</b></div><div><i className="legend-dot pink-dot"/><span>成熟果</span><b>{ripeCount ?? '—'}</b></div></div>
        </Panel>
        <Panel title="模型运行参数">
          <div className="param-list">
            <div><span>推理耗时</span><b>{analysis ? analysis.costMs : '—'} <small>ms</small></b></div>
            <div><span>单帧平均耗时</span><b>{stats ? (analysis.costMs / stats.processedFrames).toFixed(1) : '—'} <small>ms</small></b></div>
            <div><span>平均置信度</span><b>{avgConfidence != null ? avgConfidence.toFixed(1) : '—'} <small>%</small></b></div>
            <div><span>采样帧率</span><b>{result?.video?.sampleFps != null ? result.video.sampleFps : SAMPLE_FPS} <small>fps</small></b></div>
            <div><span>已处理帧数</span><b>{stats ? stats.processedFrames : '—'}{result?.video?.totalFrames ? <small> / {result.video.totalFrames}</small> : null}</b></div>
            <div><span>采收帧占比</span><b>{stats ? (stats.harvestRatio * 100).toFixed(1) : '—'} <small>%</small></b></div>
            <div><span>模型状态</span><b className={result || health.online ? 'text-ok' : 'text-warn'}>{modelStatus}</b></div>
          </div>
        </Panel>
        <Panel title="识别类别说明" extra={<span className="panel-extra-muted">后端分类</span>}>
          <div className="class-list"><div><i className="class-box ripe-box"/>成熟果 <small>RP · 达到采收标准</small></div><div><i className="class-box green-box"/>未成熟果 <small>UR · 尚未着色</small></div><div><i className="class-box turn-box"/>果梗 <small>PD · 不计入果实数</small></div></div>
        </Panel>
      </div>
    </div>
  </div>
}
