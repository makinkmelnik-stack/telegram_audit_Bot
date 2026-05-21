import { useCallback, useEffect, useState } from 'react'
import { fetchSubscriptions } from '../api/client'

const PLAN_STYLE = {
  pro:    'bg-blue-100 text-blue-700',
  agency: 'bg-purple-100 text-purple-700',
  free:   'bg-gray-100 text-gray-600',
}
const PROVIDER_ICON = {
  yukassa:        '💳',
  stripe:         '🌍',
  telegram_stars: '⭐',
  manual:         '✍️',
}

export default function Subscriptions() {
  const [data, setData] = useState(null)
  const [page, setPage] = useState(1)
  const [err, setErr]   = useState('')

  const load = useCallback(() => {
    fetchSubscriptions({ page, per_page: 20, status: 'active' })
      .then(setData)
      .catch(() => setErr('Ошибка загрузки'))
  }, [page])

  useEffect(() => { load() }, [load])

  function fmtDate(iso) {
    if (!iso) return '—'
    return new Date(iso).toLocaleDateString('ru-RU')
  }

  return (
    <div>
      <h1 className="text-xl font-bold text-gray-900 mb-4">Подписки</h1>
      {err && <p className="text-red-600 text-sm mb-3">{err}</p>}

      <div className="bg-white rounded-xl border border-gray-200 overflow-hidden">
        <table className="w-full text-sm">
          <thead className="bg-gray-50 border-b border-gray-200">
            <tr>
              {['ID', 'Пользователь', 'План', 'Провайдер', 'Сумма', 'Период до', 'Статус'].map((h) => (
                <th key={h} className="px-4 py-3 text-left text-xs font-semibold text-gray-500 uppercase tracking-wide">{h}</th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-100">
            {data?.items?.map((s) => (
              <tr key={s.id} className="hover:bg-gray-50">
                <td className="px-4 py-3 text-gray-500">{s.id}</td>
                <td className="px-4 py-3 font-medium">#{s.user_id}</td>
                <td className="px-4 py-3">
                  <span className={`text-xs px-2 py-0.5 rounded-full font-semibold ${PLAN_STYLE[s.plan] || 'bg-gray-100'}`}>
                    {s.plan}
                  </span>
                </td>
                <td className="px-4 py-3">{PROVIDER_ICON[s.provider] || ''} {s.provider}</td>
                <td className="px-4 py-3">
                  {s.amount != null
                    ? `${Number(s.amount).toLocaleString('ru-RU')} ${s.currency || ''}`
                    : '—'}
                </td>
                <td className="px-4 py-3 text-gray-600">{fmtDate(s.period_end)}</td>
                <td className="px-4 py-3">
                  <span className={`text-xs px-2 py-0.5 rounded-full ${
                    s.status === 'active' ? 'bg-green-100 text-green-700' : 'bg-gray-100 text-gray-500'
                  }`}>
                    {s.status}
                  </span>
                </td>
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
