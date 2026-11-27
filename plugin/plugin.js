/**
 * Capabilities PT — Skills, Plugins, Conectores e Ferramentas em português.
 *
 * Página própria (/catalogo-pt) + linha na barra lateral logo abaixo de Capabilities.
 * A interface é uma página HTML (shell.html) dentro de um SandboxedFrame; ela conversa com
 * o Hermes por postMessage e este plugin só repassa um conjunto FIXO de ações permitidas.
 * Os dados (descrições traduzidas, imagens) ficam na pasta de dados do plugin e são
 * atualizados por ~/.hermes/catalogo-pt/build.py (agendado via cron do Hermes).
 */
import { host, ROUTES_AREA, SandboxedFrame, SIDEBAR_NAV_AREA, SIDEBAR_NAV_PREFS_AREA } from '@hermes/plugin-sdk'
import { useEffect, useRef, useState } from 'react'
import { jsx, jsxs } from 'react/jsx-runtime'

const ID = 'catalogo-pt'
const PATH = '/catalogo-pt'

// Allow-list: the frame can only ask for these gateway calls, and only these actions.
const RPC = {
  'plugins.manage': new Set(['list', 'install', 'update', 'update_all', 'auto_update']),
  'skills.manage': new Set(['list', 'search', 'install']),
  'mcp.catalog': null,
  'toolsets.list': null
}

const dataUrl = text => 'data:text/html;charset=utf-8,' + encodeURIComponent(text)

function Page({ ctx }) {
  const frame = useRef(null)
  const [src, setSrc] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    let dead = false

    ctx.files.readText('data', 'shell.html').then(r => {
      if (dead) {
        return
      }

      if (r && r.ok) {
        setSrc(dataUrl(r.text))
      } else {
        setError('Arquivos ainda não gerados. No terminal, rode: python3 ~/.hermes/catalogo-pt/build.py')
      }
    })

    return () => {
      dead = true
    }
  }, [])

  useEffect(() => {
    const onMessage = async e => {
      const f = frame.current

      if (!f || e.source !== f.contentWindow || !e.data || !e.data.hp) {
        return
      }

      const m = e.data
      const reply = body => f.contentWindow && f.contentWindow.postMessage({ hr: 1, id: m.id, ...body }, '*')

      try {
        if (m.kind === 'file' || m.kind === 'img') {
          const name = String(m.name || '')

          if (!/^[A-Za-z0-9_\-./]+$/.test(name) || name.includes('..')) {
            throw new Error('nome de arquivo inválido')
          }

          const r = m.kind === 'file' ? await ctx.files.readText('data', name) : await ctx.files.readDataUrl('data', name)

          if (!r || !r.ok) {
            throw new Error((r && r.error) || 'arquivo não encontrado')
          }

          reply({ ok: true, data: m.kind === 'file' ? r.text : r.url })
        } else if (m.kind === 'rpc') {
          if (!Object.prototype.hasOwnProperty.call(RPC, m.method)) {
            throw new Error('ação não permitida: ' + m.method)
          }

          const actions = RPC[m.method]
          const params = m.params && typeof m.params === 'object' ? m.params : {}

          if (actions && !actions.has(params.action)) {
            throw new Error('ação não permitida: ' + m.method + ' ' + params.action)
          }

          reply({ ok: true, data: await host.request(m.method, params, 600000) })
        } else if (m.kind === 'save') {
          // Only the favourites file may be written, and only as a JSON array of short strings.
          if (m.name !== 'favs.json') {
            throw new Error('arquivo não permitido')
          }

          const arr = JSON.parse(String(m.text || '[]'))

          if (!Array.isArray(arr) || arr.length > 20000 || arr.some(x => typeof x !== 'string' || x.length > 300)) {
            throw new Error('favoritos inválidos')
          }

          const r = await ctx.files.writeText('data', 'favs.json', JSON.stringify(arr))

          if (!r || !r.ok) {
            throw new Error((r && r.error) || 'não consegui salvar')
          }

          reply({ ok: true, data: true })
        } else if (m.kind === 'copy') {
          const ok = await ctx.os.writeClipboard(String(m.text || ''))

          if (!ok) {
            throw new Error('não consegui copiar')
          }

          reply({ ok: true, data: true })
        } else if (m.kind === 'open') {
          if (!/^https:\/\//.test(String(m.url || ''))) {
            throw new Error('só links https')
          }

          reply({ ok: true, data: await ctx.os.openExternal(String(m.url)) })
        } else if (m.kind === 'confirm') {
          reply({ ok: true, data: window.confirm(String(m.text || '')) })
        } else {
          throw new Error('pedido desconhecido')
        }
      } catch (err) {
        reply({ ok: false, error: String((err && err.message) || err) })
      }
    }

    window.addEventListener('message', onMessage)

    return () => window.removeEventListener('message', onMessage)
  }, [])

  if (error) {
    return jsx('div', { className: 'p-6 text-sm text-(--ui-text-tertiary)', children: error })
  }

  if (!src) {
    return jsx('div', { className: 'p-6 text-sm text-(--ui-text-tertiary)', children: 'Carregando…' })
  }

  return jsx('div', {
    style: { height: '100%', width: '100%' },
    children: jsx(SandboxedFrame, {
      ref: frame,
      src,
      title: 'Capabilities PT',
      style: { height: '100%', width: '100%', border: 0 }
    })
  })
}

export default {
  id: ID,
  name: 'Capabilities PT',
  description: 'Skills, Plugins, Conectores e Ferramentas em português, com prints e instalação.',
  register(ctx) {
    ctx.register({ id: 'page', area: ROUTES_AREA, data: { path: PATH }, render: () => jsx(Page, { ctx }) })
    ctx.register({
      id: 'nav',
      area: SIDEBAR_NAV_AREA,
      order: 40,
      data: { codicon: 'extensions', label: 'Capabilities PT', path: PATH }
    })
    // Seat the row right under "Capabilities" (unknown ids are inert).
    ctx.register({
      id: 'nav-order',
      area: SIDEBAR_NAV_PREFS_AREA,
      data: { order: ['new-session', 'capabilities', ID + ':nav'] }
    })
  }
}
