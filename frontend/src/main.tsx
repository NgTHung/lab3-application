import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { client } from './client/client.gen'
import App from './App.tsx'
import './index.css'

// Same origin in dev (Vite proxy) and in the single-process demo (FastAPI serves dist/).
client.setConfig({ baseUrl: import.meta.env.VITE_API_BASE_URL ?? '' })

const queryClient = new QueryClient()

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <App />
    </QueryClientProvider>
  </StrictMode>,
)
