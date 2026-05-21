import { useCallback, useEffect, useState } from 'react'
import { fetchUsers, updateUser } from '../api/client'

const ROLE_BADGE = {
  free:   'bg-gray-100 text-gray-700',
  pro:    'bg-blue-100 text-blue-700',
  agency: 'bg-purple-100 text-purple-700',
  admin:  'bg-red-100 text-red-700',
}

export default function Users() {
  const [data, setData]     = useState(null)
  const [page, setPage]     = useState(1)
  const [search, setSearch] = useState('')
  const [query, setQuery]   = useState('')
  const [err, setErr]       = useState('')

  const load = useCallback(() => {
    fetchUsers({ page, per_page: 20, search: query })
      .then(setData)
      .catch(() => setErr('Ошибка загрузки'))
  }, [page, query])

  useEffect(() => { load() }, [load])

  function handleSearch(e) {
    e.preventDefault()
    setPage(1)
    setQuery(search)
  }

  async function toggleBan(user) {
    try {
      await updateUser(user.id, { is_banned: !user.is_banned })
      load()
    } catch { setErr('Ошибка обновления') }
  }

  async function changeRole(user, role) {
    try {
      await updateUser(user.id, { role })
      load()
    } catch { setErr('Ошибка обновления') }
  }

  return (
    <div>
      <h1 className="text-xl font-bold text-gray-900 mb-4">Пользователи</h1>

      {/* Search */}
      <form onSubmit={handleSearch} className="flex gap-2 mb-4">
        <input
          type="text"
          placeholder="Поиск по имени или username…"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          className="border border-gray-300 rounded-lg px-3 py-2 text-sm w-72 focus:outline-none focus:ring-2 focus:ring-blue-500"
        />
        <button type="submit" className="px-4 py-2 bg-blue-600 text-white text-sm rounded-lg hover:bg-blue-700">
          Найти
        </button>
      </form>

      {err && <p className="text-red-600 text-sm mb-3">{err}</p>}

      {/* Table */}
      <div className="bg-white rounded-xl border border-gray-200 overflow-hidden">
        <table className="w-full text-sm">
          <thead className="bg-gray-50 border-b border-gray-200">
            <tr>
              {['ID', 'Telegram ID', 'Имя', 'Username', 'Роль', 'Статус', 'Действия'].map((h) => (
                <th key={h} className="px-4 py-3 text-left text-xs font-semibold text-gray-500 uppercase tracking-wide">
                  {h}
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-100">
            {data?.items?.map((u) => (
              <tr key={u.id} className="hover:bg-gray-50">
                <td className="px-4 py-3 text-gray-500">{u.id}</td>
                <td className="px-4 py-3 font-mono text-xs">{u.telegram_id}</td>
                <td className="px-4 py-3 font-medium">{u.first_name || '—'}</td>
                <td className="px-4 py-3 text-gray-500">{u.username ? `@${u.username}` : '—'}</td>
                <td className="px-4 py-3">
                  <select
                    value={u.role}
                    onChange={(e) => changeRole(u, e.target.value)}
                    className={`text-xs font-medium px-2 py-1 rounded-full border-0 cursor-pointer ${ROLE_BADGE[u.role] || 'bg-gray-100'}`}
                  >
                    {['free', 'pro', 'agency', 'admin'].map((r) => (
                      <option key={r} value={r}>{r}</option>
                    ))}
                  </select>
                </td>
                <td className="px-4 py-3">
                  {u.is_banned
                    ? <span className="text-xs bg-red-100 text-red-700 px-2 py-0.5 rounded-full">Заблокирован</span>
                    : <span className="text-xs bg-green-100 text-green-700 px-2 py-0.5 rounded-full">Активен</span>}
                </td>
                <td className="px-4 py-3">
                  <button
                    onClick={() => toggleBan(u)}
                    className={`text-xs px-2 py-1 rounded-lg transition-colors ${
                      u.is_banned
                        ? 'bg-green-50 text-green-700 hover:bg-green-100'
                        : 'bg-red-50 text-red-700 hover:bg-red-100'
                    }`}
                  >
                    {u.is_banned ? 'Разблокировать' : 'Заблокировать'}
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

      {/* Pagination */}
      {data && data.total_pages > 1 && (
        <Pagination page={page} totalPages={data.total_pages} onPage={setPage} />
      )}
    </div>
  )
}

function Pagination({ page, totalPages, onPage }) {
  return (
    <div className="flex items-center justify-between mt-4">
      <span className="text-sm text-gray-500">Стр. {page} из {totalPages}</span>
      <div className="flex gap-1">
        <button
          disabled={page <= 1}
          onClick={() => onPage(page - 1)}
          className="px-3 py-1.5 text-sm border border-gray-300 rounded-lg disabled:opacity-40 hover:bg-gray-50"
        >←</button>
        <button
          disabled={page >= totalPages}
          onClick={() => onPage(page + 1)}
          className="px-3 py-1.5 text-sm border border-gray-300 rounded-lg disabled:opacity-40 hover:bg-gray-50"
        >→</button>
      </div>
    </div>
  )
}
