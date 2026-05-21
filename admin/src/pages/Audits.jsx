import { useCallback, useEffect, useState } from 'react'
import { fetchAudits } from '../api/client'

const STATUS_STYLE = {
  completed: 'bg-green-100 text-green-700',
  running:   'bg-blue-100 text-blue-700',
  pending:   'bg-yellow-100 text-yellow-700',
  failed:    'bg-red-100 text-red-700',
}

export default function Audits() {
  const [data, setData] = useState(null)
  const [page, setPage] = useState(1)
  const [err, setErr]   = useState('')

  const load = useCallback(() => {
    fetchAudits({ page, per_page: 20 })
      .then(setData)
      .catch(() => setErr('Ошибка загрузки'))
  }, [page])

  useEffect(() => { load() }, [load])

  function fmtDate(iso) {
    if (!iso) return '—'
    return new Date(iso).toLocaleString('ru-RU', { dateStyle: 'short', timeStyle: 'short' })
  }

  return (
    <div>
      <h1 className="text-xl font-bold text-gray-900 mb-4">Аудиты</h1>
      {err && <p className="text-red-600 text-sm mb-3">{err}</p>}

      <div className="bg-white rounded-xl border border-gray-200 overflow-hidden">
        <table className="w-full text-sm">
          <thead className="bg-gray-50 border-b border-gray-200">
            <tr>
              {['ID', 'Магазин', 'Статус', 'Товаров', 'Проблем', 'Здоровье', 'Завершён'].map((h) => (
                <th key={h} className="px-4 py-3 text-left text-xs font-semibold text-gray-500 uppercase tracking-wide">{h}</th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-100">
            {data?.items?.map((a) => (
              <tr key={a.id} className="hover:bg-gray-50">
                <td className="px-4 py-3 text-gray-500">{a.id}</td>
                <td className="px-4 py-3 font-medium">{a.store_id}</td>
                <td className="px-4 py-3">
                  <span className={`text-xs px-2 py-0.5 rounded-full font-medium ${STATUS_STYLE[a.status] || 'bg-gray-100'}`}>
                    {a.status}
                  </span>
                </td>
                <td className="px-4 py-3">{a.products_total?.toLocaleString('ru-RU') ?? '—'}</td>
                <td className="px-4 py-3">{a.issues_count?.toLocaleString('ru-RU') ?? '—'}</td>
                <td className="px-4 py-3">
                  <div className="flex items-center gap-2">
                    <div className="w-16 bg-gray-200 rounded-full h-1.5">
                      <div className="bg-blue-500 h-1.5 rounded-full" style={{ width: `${a.health_pct}%` }} />
                    </div>
                    <span className="text-xs text-gray-600">{a.health_pct.toFixed(0)}%</span>
                  </div>
                </td>
                <td className="px-4 py-3 text-gray-500">{fmtDate(a.finished_at)}</td>
              </tr>
            ))}
            {!data?.items?.length && (
              <tr><td colSpan={7} className="px-4 py-8 text-center text-gray-400">Нет данных</td></tr>
            )}
          </tbody>
        </table>
      </div>

      {data && data.total_pages > 1 && (
        <div className="flex justify-between items-center mt-4">
          <span className="text-sm text-gray-500">Стр. {page} из {data.total_pages}</span>
          <div className="flex gap-1">
            <button disabled={page <= 1} onClick={() => setPage(p => p - 1)}
              className="px-3 py-1.5 text-sm border border-gray-300 rounded-lg disabled:opacity-40">←</button>
            <button disabled={page >= data.total_pages} onClick={() => setPage(p => p + 1)}
              className="px-3 py-1.5 text-sm border border-gray-300 rounded-lg disabled:opacity-40">→</button>
          </div>
        </div>
      )}
    </div>
  )
}
