import type { ReactNode } from 'react'

const paths: Record<string, ReactNode> = {
  book: <><path d="M12 7v14M3 4h4a5 5 0 0 1 5 3 5 5 0 0 1 5-3h4v15h-5a6 6 0 0 0-4 2 6 6 0 0 0-4-2H3z" /></>,
  menu: <path d="M4 6h16M4 12h16M4 18h16" />,
  panel: <><rect x="3" y="3" width="18" height="18" rx="2" /><path d="M9 3v18m7-12-3 3 3 3" /></>,
  history: <path d="M3 12a9 9 0 1 0 9-9 9.75 9.75 0 0 0-6.74 2.74L3 8m0-5v5h5m4-1v5l4 2" />,
  edit: <path d="M12 3H5a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7m-3-8 3 3m-1-5a2 2 0 0 1 3 3l-9 9-4 1 1-4z" />,
  info: <><circle cx="12" cy="12" r="9" /><path d="M12 11v5m0-8h.01" /></>,
  close: <path d="m6 6 12 12M18 6 6 18" />,
  up: <path d="m5 12 7-7 7 7m-7-7v14" />,
  diagonal: <path d="M7 17 17 7M7 7h10v10" />,
  down: <path d="m6 9 6 6 6-6" />,
  stop: <rect x="6" y="6" width="12" height="12" rx="2" />,
  sliders: <path d="M4 7h16M4 17h16M9 4v6m6 4v6" />,
  compare: <><rect x="3" y="4" width="18" height="16" rx="2" /><path d="M12 4v16" /></>,
  warning: <><path d="M10.3 4.9 2.9 18a2 2 0 0 0 1.7 3h14.8a2 2 0 0 0 1.7-3L13.7 4.9a2 2 0 0 0-3.4 0Z" /><path d="M12 9v4m0 4h.01" /></>,
  thumbs: <path d="M7 10v11m0-11 5-7a2 2 0 0 1 2 2v4h5a2 2 0 0 1 2 2.4l-1.5 8A2 2 0 0 1 17.5 21H5a2 2 0 0 1-2-2v-7a2 2 0 0 1 2-2z" />,
  check: <path d="m5 12 4 4L19 6" />,
  back: <path d="m12 19-7-7 7-7m-7 7h14" />,
}

export function Icon({ name, size = 20 }: { name: keyof typeof paths; size?: number }) {
  return <svg aria-hidden="true" width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinecap="round" strokeLinejoin="round">{paths[name]}</svg>
}

