export default function Panel({ title, extra, children, className = '' }) {
  return <section className={`panel ${className}`}>
    <div className="panel-head"><div className="panel-title"><span className="panel-mark" />{title}</div>{extra && <div className="panel-extra">{extra}</div>}</div>
    {children}
  </section>
}