import { useEffect } from 'react'

const APP_NAME = 'CivicFlow AI'

/** Gives each page its own browser tab title, which also helps screen reader users. */
export function usePageTitle(title) {
  useEffect(() => {
    document.title = title ? `${title} · ${APP_NAME}` : APP_NAME
  }, [title])
}
