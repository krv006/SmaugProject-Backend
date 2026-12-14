# Frontend uchun: lokal ishlab chiqishda backendga ulanish

| | |
|---|---|
| Server | `https://smart.thesofmebel.uz` |
| API prefiksi | `/api/v1` |
| Swagger (jonli hujjat) | `https://smart.thesofmebel.uz/docs` |
| Endpoint'lar tavsifi | [API.md](API.md) |

Hisob kerak bo'lsa, tizim Admin'idan so'rang (`POST /api/v1/users`).

## Qaysi yo'lni tanlash kerak

Backend tokenlarni `httpOnly`, `SameSite=Strict` cookie'da beradi. `http://localhost:5173` sahifasidan `smart.thesofmebel.uz` ga to'g'ridan-to'g'ri yuborilgan so'rov boshqa saytga so'rov hisoblanadi, shuning uchun brauzer cookie'ni **yubormaydi**. Ikki yo'l bor:

| | 1. Vite proxy (tavsiya) | 2. Bearer token |
|---|---|---|
| So'rov manzili | `/api/v1/...` (nisbiy) | `https://smart.thesofmebel.uz/api/v1/...` |
| Autentifikatsiya | cookie (avtomatik) | `Authorization: Bearer <token>` |
| Sessiyani yangilash | ishlaydi (7 kungacha) | yo'q, 15 daqiqadan keyin qayta login |
| Sahifa yangilansa | sessiya saqlanadi | qayta login |
| CORS kerakmi | yo'q | ha |
| Safari | ishlamaydi (quyida) | ishlaydi |

## 1-yo'l: Vite proxy

Brauzer faqat `localhost:5173` bilan gaplashadi, `/api` so'rovlarini esa Vite serverga uzatadi.

`vite.config.ts` (mavjud sozlamalaringizga `server` qismini qo'shing):

```ts
import { defineConfig } from 'vite'

export default defineConfig({
  server: {
    port: 5173,
    proxy: {
      '/api': {
        target: 'https://smart.thesofmebel.uz',
        changeOrigin: true,
      },
    },
  },
})
```

So'rov yordamchisi. Access token tugasa (`401`), bir marta `refresh` qilib, so'rovni qaytaradi:

```ts
const API = '/api/v1'

let refreshing: Promise<boolean> | null = null

// Bir vaqtda bir nechta so'rov 401 olsa ham, refresh bitta bo'ladi
function refreshSession(): Promise<boolean> {
  refreshing ??= fetch(`${API}/auth/refresh`, { method: 'POST' })
    .then((r) => r.ok)
    .finally(() => {
      refreshing = null
    })
  return refreshing
}

export async function api(path: string, init: RequestInit = {}): Promise<Response> {
  let res = await fetch(API + path, init)
  const isAuthCall = path === '/auth/login' || path === '/auth/refresh'
  if (res.status === 401 && !isAuthCall && (await refreshSession())) {
    res = await fetch(API + path, init)
  }
  return res
}
```

Login:

```ts
const res = await api('/auth/login', {
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify({ email, password }),
})
const data = await res.json()
if (!res.ok) throw data.error
const user = data.user // cookie'ni brauzer o'zi saqlaydi
```

Sahifa ochilganda `api('/me')` chaqiring: `200` bo'lsa foydalanuvchi kirgan, `401` bo'lsa login sahifasi.

**Safari:** cookie `Secure` belgisi bilan keladi, Safari uni `http://localhost` da saqlamaydi. Ishlab chiqishda Chrome yoki Firefox ishlating.

## 2-yo'l: Bearer token

`http://localhost:5173` serverda CORS ro'yxatiga qo'shilgan. Manzil aynan shunday bo'lishi kerak: `127.0.0.1:5173` yoki boshqa port ishlamaydi.

`.env.local`:

```
VITE_API_URL=https://smart.thesofmebel.uz/api/v1
```

So'rov yordamchisi va login:

```ts
const API = import.meta.env.VITE_API_URL

// Token xotirada turadi (localStorage'ga yozmang)
let token: string | null = null

export async function api(path: string, init: RequestInit = {}): Promise<Response> {
  const headers = new Headers(init.headers)
  if (token) headers.set('Authorization', `Bearer ${token}`)
  const res = await fetch(API + path, { ...init, headers })
  if (res.status === 401) token = null // login sahifasiga yo'naltiring
  return res
}

export async function login(email: string, password: string) {
  const res = await api('/auth/login', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ email, password }),
  })
  const data = await res.json()
  if (!res.ok) throw data.error
  token = data.access_token // data.expires_in = 900 soniya
  return data.user
}
```

`credentials: 'include'` kerak emas.

Bu yo'lning cheklovlari:

- `/auth/refresh` faqat cookie'ni o'qiydi, shuning uchun 15 daqiqadan keyin qayta login qilinadi.
- `Content-Disposition` header'ini JavaScript o'qiy olmaydi: yuklab olinadigan fayl nomini o'zingiz bering.
- `Retry-After` header'ini ham o'qib bo'lmaydi; kutish vaqti xato matnida bor.
- Server `500` qaytarsa, brauzer uni CORS xatosi qilib ko'rsatadi. CORS xatosi chiqsa, avval Network bo'limida status kodini tekshiring.

## Ikkala yo'l uchun umumiy

### Xato formati

```json
{"error": {"code": "AUTH_INVALID", "message": "Email yoki parol noto'g'ri", "details": {}}}
```

`message` o'zbek tilida, uni foydalanuvchiga ko'rsatsa bo'ladi. Dasturiy tekshiruv uchun `code` dan foydalaning (ro'yxati Swagger'dagi `ErrorCode` sxemasida). Proksi xatolari (`413`, `502`) JSON emas, HTML qaytaradi.

### Fayl yuklash

`Content-Type` ni qo'lda bermang, brauzer o'zi qo'yadi:

```ts
const form = new FormData()
form.append('file', file)
await api('/files/upload', { method: 'POST', body: form })
```

### Eksport (CSV, XLSX)

```ts
const res = await api(`/questions/${id}/export?format=xlsx`)
const url = URL.createObjectURL(await res.blob())
const a = document.createElement('a')
a.href = url
a.download = `${name}.xlsx`
a.click()
URL.revokeObjectURL(url)
```

### Login cheklovi va logout

- 5 marta noto'g'ri urinishdan keyin shu email uchun 15 daqiqa `429` qaytadi.
- `POST /auth/logout` foydalanuvchining **barcha** sessiyalarini yopadi. Bitta test hisobini bir necha kishi ishlatsa, birining logout'i boshqalarnikini ham uzadi.

## Prodga chiqishdan oldin

CORS'dagi `localhost:5173` ruxsati faqat ishlab chiqish davri uchun, keyin olib tashlanadi.
