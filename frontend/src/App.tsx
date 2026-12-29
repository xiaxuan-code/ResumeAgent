import { useEffect, useRef, useState } from 'react'
import { Button, Input, message, Modal, Spin, Upload } from 'antd'
import type { UploadProps } from 'antd'
import './profile.css'
import './chat-style.css'
import ProfileSuggestionCard, { type ProfileSuggestion } from './ProfileSuggestionCard'
import MarkdownMessage from './MarkdownMessage'
import AttachmentBadge, { type SavedAttachment } from './AttachmentBadge'
import { ArrowUp, BriefcaseBusiness, ChevronDown, FileText, LogOut, Paperclip, Plus, Sparkles, Wrench, X } from 'lucide-react'

type ToolTrace = { tool: string; input: string; observation: string; status?: string; duration_ms?: string }
type ChatMessage = { role: 'assistant' | 'user'; content: string; trace?: ToolTrace[]; profile_suggestion?: ProfileSuggestion | null; attachment?: SavedAttachment | null }
type ConversationItem = { id: number; title: string }
const profileFields = ['target_role', 'industry', 'experience', 'skills', 'preferences'] as const
const profileLabels: Record<typeof profileFields[number], string> = { target_role: '目标岗位', industry: '目标行业', experience: '工作/项目年限', skills: '技术栈与核心技能', preferences: '求职偏好（城市、薪资等）' }
const API = import.meta.env.VITE_API_URL || 'http://localhost:8000'
const opening: ChatMessage = { role: 'assistant', content: '你好，我是你的求职搭子。我们可以先从目标岗位聊起，我会逐步了解你的方向和经历，再一起把简历打磨得更有针对性。\n\n你最近最想投递什么岗位？' }

export default function App() {
  const [active, setActive] = useState<'chat' | 'profile'>('chat')
  const [messages, setMessages] = useState<ChatMessage[]>([opening])
  const [input, setInput] = useState('')
  const [conversationId, setConversationId] = useState<number>()
  const [busy, setBusy] = useState(false)
  const [pendingFile, setPendingFile] = useState<File | null>(null)
  const [conversations, setConversations] = useState<ConversationItem[]>([])
  const [profile, setProfile] = useState<Record<string, string>>({})
  const [profileDraft, setProfileDraft] = useState<Record<string, string>>({})
  const [profileOpen, setProfileOpen] = useState(false)
  const [onboarding, setOnboarding] = useState(false)
  const [token, setToken] = useState(() => localStorage.getItem('resume_agent_token') || '')
  const [sessionUser, setSessionUser] = useState<{ display_name: string; email: string }>()
  const userAvatar = sessionUser?.display_name?.slice(0, 1) || '求'
  const endRef = useRef<HTMLDivElement>(null)

  async function refreshConversations() {
    try { const res = await fetch(`${API}/api/conversations`, { headers: { Authorization: `Bearer ${token}` } }); if (res.ok) setConversations(await res.json()) } catch { /* backend may still be starting */ }
  }
  useEffect(() => {
    if (!token) return
    void refreshConversations()
    fetch(`${API}/api/profile`, { headers: { Authorization: `Bearer ${token}` } }).then(r => r.ok ? r.json() : { data: {}, exists: true }).then(d => { setProfile(d.data || {}); if (d.exists === false) { setProfileDraft({}); setOnboarding(true); setProfileOpen(true) } }).catch(() => {})
    fetch(`${API}/api/auth/me`, { headers: { Authorization: `Bearer ${token}` } }).then(r => r.ok ? r.json() : null).then(d => { if (d) setSessionUser(d); else logout() }).catch(() => {})
  }, [token])

  function logout() { localStorage.removeItem('resume_agent_token'); setToken(''); setSessionUser(undefined); setConversationId(undefined); setMessages([opening]); setActive('chat') }

  async function openConversation(id: number) {
    try { const res = await fetch(`${API}/api/conversations/${id}`, { headers: { Authorization: `Bearer ${token}` } }); const data = await res.json(); if (!res.ok) throw new Error(data.detail); setConversationId(id); setMessages(data.messages); setActive('chat') }
    catch (err) { message.error(err instanceof Error ? err.message : '无法加载对话') }
  }

  async function saveProfile() {
    try { const res = await fetch(`${API}/api/profile`, { method: 'PUT', headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` }, body: JSON.stringify({ data: profileDraft }) }); const data = await res.json(); if (!res.ok) throw new Error(data.detail); setProfile(data.data); setProfileOpen(false); setOnboarding(false); message.success('求职画像已保存') }
    catch (err) { message.error(err instanceof Error ? err.message : '保存失败') }
  }

  async function dismissOnboarding() {
    if (onboarding) {
      try { await fetch(`${API}/api/profile`, { method: 'PUT', headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${token}` }, body: JSON.stringify({ data: {} }) }) } catch { /* allow the user to continue */ }
      setOnboarding(false)
    }
    setProfileOpen(false)
  }

  async function send(text = input) {
    const value = text.trim()
    if ((!value && !pendingFile) || busy) return
    const shownMessage = value || '请结合附件和我的求职情况，帮我看看。'
    setMessages(prev => [...prev, { role: 'user', content: shownMessage }]); setInput(''); setBusy(true)
    try {
      const form = new FormData(); form.append('message', value || '请结合附件和我的求职情况，帮我看看。'); if (conversationId) form.append('conversation_id', String(conversationId)); if (pendingFile) form.append('file', pendingFile)
      const res = await fetch(`${API}/api/chat`, { method: 'POST', headers: { Authorization: `Bearer ${token}` }, body: form })
      const data = await res.json()
      if (!res.ok) throw new Error(data.detail || '对话请求失败')
      setPendingFile(null); setConversationId(data.conversation_id); setMessages(prev => [...prev.map((item, index) => index === prev.length - 1 && item.role === 'user' ? { ...item, attachment: data.attachment } : item), { role: 'assistant', content: data.reply, trace: data.trace || [], profile_suggestion: data.profile_suggestion }]); void refreshConversations()
    } catch (err) { message.error(err instanceof Error ? err.message : '连接失败，请确认后端已启动') }
    finally { setBusy(false); setTimeout(() => endRef.current?.scrollIntoView({ behavior: 'smooth' }), 30) }
  }

  function resolveSuggestion(suggestion: ProfileSuggestion, updatedProfile: Record<string, string>) {
    setProfile(updatedProfile)
    setMessages(prev => prev.map(item => item.profile_suggestion?.message_id === suggestion.message_id ? { ...item, profile_suggestion: suggestion } : item))
  }
  function removeAttachment(id: number) { setMessages(prev => prev.map(item => item.attachment?.id === id ? { ...item, attachment: null } : item)) }

  const uploadProps: UploadProps = {
    accept: '.pdf,.docx,.txt,.md', showUploadList: false, beforeUpload: file => {
      if (file.size > 10 * 1024 * 1024) { message.error('附件不能超过 10 MB'); return false }
      setPendingFile(file)
      return false
    },
  }

  if (!token) return <AuthScreen onSuccess={(newToken, user) => { localStorage.setItem('resume_agent_token', newToken); setSessionUser(user); setConversationId(undefined); setMessages([opening]); setActive('chat'); setToken(newToken) }} />
  return <div className="app-shell">
    <aside className="sidebar">
      <div className="brand"><div className="brand-mark"><Sparkles size={19} /></div><span>ResumeAgent</span><span className="brand-pill">BETA</span></div>
      <button className={`nav-item ${active === 'chat' ? 'selected' : ''}`} onClick={() => setActive('chat')}><Sparkles size={17}/><span>求职助手</span></button>
      <div className="sidebar-rule" />
      <div className="history-label">最近对话 <button title="新对话" onClick={() => { setMessages([opening]); setConversationId(undefined); setActive('chat') }}><Plus size={16}/></button></div>
      <div className="history-list">{conversations.length ? conversations.map(item => <button className={`history-item ${conversationId === item.id ? 'current' : ''}`} key={item.id} title={item.title} onClick={() => openConversation(item.id)}><span className="history-dot"/>{item.title}</button>) : <div className="empty-history">还没有对话记录</div>}</div>
      <div className="sidebar-bottom"><button className="profile profile-button" onClick={() => setActive('profile')}><div className="avatar">{userAvatar}</div><div><strong>{sessionUser?.display_name || '求职者'}</strong><small>{sessionUser?.email || '个人工作台'}</small></div></button></div>
    </aside>

    <main className="main-area">
      <header className="topbar"><div className="breadcrumb">工作台 <span>/</span> <b>{active === 'chat' ? '求职助手' : '个人中心'}</b></div></header>
      {active === 'chat' ? <section className="chat-page doubao-chat">
        <div className="chat-content">
          {messages.length === 1 && !conversationId && <div className="welcome-block"><div className="welcome-spark"><Sparkles size={24}/></div><h1>你好，今天想聊聊什么？</h1><p>无论是探索职业方向，还是优化简历表达，我都可以陪你一起梳理。</p></div>}
          <div className="chat-stream">{messages.map((item, i) => <div className={`message-row ${item.role}`} key={i}>{item.role === 'assistant' && <div className="assistant-avatar"><Sparkles size={16}/></div>}<div className="message-bubble">{item.role === 'assistant' ? <MarkdownMessage content={item.content}/> : <div>{item.content}</div>}{item.attachment && <AttachmentBadge attachment={item.attachment} api={API} token={token} onRemove={removeAttachment}/>} {item.role === 'assistant' && item.trace && item.trace.length > 0 && <details className="tool-trace"><summary><Wrench size={13}/> 查看工具调用 · {item.trace.length}</summary>{item.trace.map((step, index) => <div className="tool-step" key={index}><strong>{step.tool}</strong><span>{step.status === 'success' ? '已完成' : step.status === 'failed' ? '失败' : step.status === 'skipped' ? '已跳过' : ''}{step.duration_ms ? ` · ${step.duration_ms} ms` : ''}</span><span>{step.input}</span><p>{step.observation}</p></div>)}</details>}{item.profile_suggestion && <ProfileSuggestionCard key={item.profile_suggestion.message_id} suggestion={item.profile_suggestion} api={API} token={token} onResolved={resolveSuggestion}/>}</div>{item.role === 'user' && <div className="user-avatar">{userAvatar}</div>}</div>)}{busy && <div className="message-row assistant"><div className="assistant-avatar"><Sparkles size={16}/></div><div className="message-bubble typing"><Spin size="small"/> 正在整理思路…</div></div>}<div ref={endRef}/></div>
          {messages.length === 1 && <div className="suggestions"><span>试着问我</span><button onClick={() => send('我想转行做产品经理，之前有三年运营经验，应该怎么准备？')}>帮我规划转行产品经理 <ArrowUp size={13}/></button><button onClick={() => send('我有一些项目经历，帮我梳理成简历上的成果。')}>把项目经历写得更有说服力 <ArrowUp size={13}/></button><button onClick={() => document.querySelector<HTMLInputElement>('.resume-upload-hook input[type=file]')?.click()}>上传附件并一起讨论 <FileText size={13}/></button></div>}
          <div className="composer">{pendingFile && <div className="pending-file"><FileText size={15}/><span title={pendingFile.name}>{pendingFile.name}</span><button onClick={() => setPendingFile(null)} title="移除附件"><X size={14}/></button></div>}<div className="composer-input-row"><Upload className="resume-upload-hook" {...uploadProps}><button className="attach-button" title="添加 PDF、DOCX、TXT 或 MD 附件"><Paperclip size={19}/></button></Upload><Input.TextArea value={input} onChange={e => setInput(e.target.value)} onPressEnter={e => { if (!e.shiftKey) { e.preventDefault(); send() } }} placeholder="给求职顾问发消息，或添加附件…" autoSize={{ minRows: 1, maxRows: 6 }} bordered={false}/></div><div className="composer-footer"><span className="model-label" title={`当前模型：${import.meta.env.VITE_DEEPSEEK_MODEL || 'deepseek-chat'}`}><span className="model-indicator"/><b>DeepSeek</b><span className="model-name">{import.meta.env.VITE_DEEPSEEK_MODEL || 'deepseek-chat'}</span></span><Button className="send-button" type="primary" shape="circle" icon={<ArrowUp size={17}/>} onClick={() => send()} disabled={(!input.trim() && !pendingFile) || busy}/></div></div>
          <div className="privacy-note">AI 建议仅供参考，请以真实经历和个人判断为准</div>
        </div>
      </section> : <section className="profile-center"><div className="profile-center-wrap"><div className="eyebrow"><span className="eyebrow-line"/> YOUR CAREER PROFILE</div><h1>个人中心</h1><p className="page-sub">管理你的账号信息与求职画像，让建议更贴近你的目标。</p><div className="account-card"><div className="account-avatar">{sessionUser?.display_name?.slice(0, 1) || '求'}</div><div className="account-meta"><strong>{sessionUser?.display_name || '求职者'}</strong><span>{sessionUser?.email}</span></div><button onClick={logout}><LogOut size={15}/>退出登录</button></div><div className="profile-section-head"><div><h2>求职画像</h2><p>这些信息会作为 AI 对话和简历建议的背景</p></div><Button onClick={() => { setProfileDraft(profile); setProfileOpen(true) }}>编辑画像</Button></div><div className="profile-cards">{profileFields.map(field => <div className="profile-info-card" key={field}><span>{profileLabels[field]}</span><p>{profile[field] || '尚未填写'}</p></div>)}</div><div className="profile-tip"><Sparkles size={16}/><span>画像越完整，求职建议越有针对性。可以先填写目标岗位、相关经验和技术栈。</span></div></div></section>}
    </main>
    <Modal title={onboarding ? '先认识一下你' : '我的求职画像'} open={profileOpen} onCancel={dismissOnboarding} onOk={saveProfile} okText={onboarding ? '保存并开始' : '保存画像'} cancelText={onboarding ? '稍后再填' : '取消'}>
      <p className="profile-hint">{onboarding ? '简单填写几项求职信息，求职顾问就能更快给你有针对性的建议。也可以稍后再补充。' : '填写的信息会作为对话背景，帮助 Agent 给出更贴合你的建议。'}</p>
      {profileFields.map(field => <label className="profile-input" key={field}><span>{profileLabels[field]}</span><Input.TextArea autoSize={{ minRows: field === 'skills' || field === 'preferences' ? 2 : 1, maxRows: 4 }} value={profileDraft[field] || ''} onChange={e => setProfileDraft(prev => ({ ...prev, [field]: e.target.value }))} placeholder={`填写${profileLabels[field]}`} /></label>)}
    </Modal>
  </div>
}

function AuthScreen({ onSuccess }: { onSuccess: (token: string, user: { display_name: string; email: string }) => void }) {
  const [mode, setMode] = useState<'login' | 'register'>('login')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [name, setName] = useState('')
  const [loading, setLoading] = useState(false)

  async function submit() {
    if (!email.trim() || !password) { message.warning('请填写邮箱和密码'); return }
    if (mode === 'register' && password.length < 8) { message.warning('密码至少需要 8 位'); return }
    setLoading(true)
    try {
      const res = await fetch(`${API}/api/auth/${mode}`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ email, password, display_name: name || '求职者' }) })
      const data = await res.json()
      if (!res.ok) throw new Error(data.detail || '认证失败')
      onSuccess(data.access_token, data.user)
    } catch (err) { message.error(err instanceof Error ? err.message : '无法连接后端') }
    finally { setLoading(false) }
  }

  return <main className="auth-page"><div className="auth-decoration auth-decoration-one"/><div className="auth-decoration auth-decoration-two"/><section className="auth-card"><div className="auth-brand"><div className="brand-mark"><Sparkles size={19}/></div><span>ResumeAgent</span></div><div className="auth-heading"><div className="auth-icon"><BriefcaseBusiness size={20}/></div><h1>{mode === 'login' ? '欢迎回来' : '创建你的求职工作台'}</h1><p>{mode === 'login' ? '登录后继续完善你的求职计划' : '保存求职画像、对话和简历诊断记录'}</p></div><div className="auth-tabs"><button className={mode === 'login' ? 'active' : ''} onClick={() => setMode('login')}>登录</button><button className={mode === 'register' ? 'active' : ''} onClick={() => setMode('register')}>注册</button></div>{mode === 'register' && <label className="auth-field"><span>怎么称呼你</span><Input value={name} onChange={e => setName(e.target.value)} placeholder="你的名字" autoComplete="name"/></label>}<label className="auth-field"><span>邮箱</span><Input value={email} onChange={e => setEmail(e.target.value)} placeholder="name@example.com" autoComplete="email" onPressEnter={submit}/></label><label className="auth-field"><span>密码</span><Input.Password value={password} onChange={e => setPassword(e.target.value)} placeholder={mode === 'register' ? '至少 8 位' : '输入密码'} autoComplete={mode === 'login' ? 'current-password' : 'new-password'} onPressEnter={submit}/></label><Button type="primary" className="auth-submit" loading={loading} onClick={submit}>{mode === 'login' ? '登录工作台' : '创建账号'}</Button><div className="auth-note">账号数据保存在当前求职工作台中</div></section><footer className="auth-footer">ResumeAgent · 让每一段经历都更有方向</footer></main>
}
