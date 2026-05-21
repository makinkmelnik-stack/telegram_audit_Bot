import { useCallback, useEffect, useState } from 'react'
import { deleteStore, fetchStores } from '../api/client'

export default function Stores() {
  const [data, setData]   = useState(null)
  const [page, setPage]   = useState(1)
  const [err, setErr]     = useState('')

  const load = useCallback(() => {
    fetchStores({ page, per_page: 20 })
      .then(setData)
      .catch(() => setErr('Ошибка загрузки'))
  }, [page])

  useEffect(() => { load() }, [load])

  async function handleDelete(store) {
    if (!confirm(`Удалить магазин «${store.name}»?`)) return
    try {
      await deleteStore(store.id)
      load()
    } catch { setErr('Ошибка удаления') }
  }

  return (
    <div>
      <h1 className="text-xl font-bold text-gray-900 mb-4">Магазины</h1>
      {err && <p className="text-red-600 text-sm mb-3">{err}</p>}

      <div className="bg-white rounded-xl border border-gray-200 overflow-hidden">
        <table className="w-full text-sm">
          <thead className="bg-gray-50 border-b border-gray-200">
            <tr>
              {['ID', 'Название', 'URL', 'Товаров', 'Расписание', 'Статус', ''].map((h) => (
                <th key={h} className="px-4 py-3 text-left text-xs font-semibold text-gray-500 uppercase tracking-wide">{h}</th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-100">
            {data?.items?.map((s) => (
              <tr key={s.id} className="hover:bg-gray-50">
                <td className="px-4 py-3 text-gray-500">{s.id}</td>
                <td className="px-4 py-3 font-medium">{s.name}</td>
                <td className="px-4 py-3 max-w-xs">
                  <a href={s.url} target="_blank" rel="noopener noreferrer"
                    className="text-blue-600 hover:underline truncate block max-w-[180px]">{s.url}</a>
                </td>
                <td className="px-4 py-3">{s.products_count.toLocaleString('ru-RU')}</td>
                <td className="px-4 py-3 text-gray-500">{s.audit_schedule}</td>
                <td className="px-4 py-3">
                  {s.is_active
                    ? <span className="text-xs bg-green-100 text-green-700 px-2 py-0.5 rounded-full">Активен</span>
                    : <span className="text-xs bg-gray-100 text-gray-500 px-2 py-0.5 rounded-full">Неактивен</span>}
                </td>
                <td className="px-4 py-3">
                  <button onClick={() => handleDelete(s)}
                    className="text-xs px-2 py-1 bg-red-50 text-red-700 hover:bg-red-100 rounded-lg">
                    Удалить
                  </button>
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
