import { createContext, useContext, useEffect, useRef } from 'react'

export const DirectoryActivity = createContext(true)

// Retained sections keep drafts, while a section re-entering the viewport
// refreshes its server data through the existing request layer.
export function useDirectoryActivation(refresh: () => void) {
  const active = useContext(DirectoryActivity)
  const previous = useRef(active)
  const callback = useRef(refresh)
  callback.current = refresh
  useEffect(()=>{
    if (active && !previous.current) callback.current()
    previous.current = active
  },[active])
}
