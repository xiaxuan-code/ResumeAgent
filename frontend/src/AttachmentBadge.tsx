import { useState } from 'react'
import { message, Popconfirm } from 'antd'
import { FileText, Trash2 } from 'lucide-react'

export type SavedAttachment = { id: number; filename: string }

export default function AttachmentBadge({ attachment, api, token, onRemove }: {
  attachment: SavedAttachment
  api: string
  token: string
  onRemove: (id: number) => void
}) {
  const [busy, setBusy] = useState(false)
  async function remove() {
    setBusy(true)
    try {
      const res = await fetch(`${api}/api/attachments/${attachment.id}`, { method: 'DELETE', headers: { Authorization: `Bearer ${token}` } })
      const data = await res.json()
      if (!res.ok) throw new Error(data.detail || '移除失败')
      onRemove(attachment.id)
      message.success('附件上下文已移除')
    } catch (err) { message.error(err instanceof Error ? err.message : '移除失败') }
    finally { setBusy(false) }
  }
  return <div className="saved-attachment"><FileText size={14}/><span>{attachment.filename}</span><Popconfirm title="移除这份附件的对话上下文？" onConfirm={remove} okText="移除" cancelText="取消"><button disabled={busy} title="移除附件"><Trash2 size={13}/></button></Popconfirm></div>
}
