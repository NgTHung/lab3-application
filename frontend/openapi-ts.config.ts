import { defineConfig } from '@hey-api/openapi-ts'

// Generates typed fetch functions + TanStack Query helpers from the backend contract.
// Run `npm run gen` after the backend changes app/schemas.py and re-exports openapi.json.
export default defineConfig({
  input: '../contracts/openapi.json',
  output: 'src/client',
  plugins: ['@hey-api/client-fetch', '@tanstack/react-query'],
})
