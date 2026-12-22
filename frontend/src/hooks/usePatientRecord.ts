import { useDirectoryActivation } from './useDirectoryActivation'
import { createContext, useContext, useCallback, useEffect, useRef, useState } from 'react'
import { breastApi } from '../services/breastApi'
import type { BreastProfile, Workflow } from '../services/breastApi'

type SharedRecord = { patientId: string; record: ReturnType<typeof useLocalRecord> }
export const PatientRecordContext = createContext<SharedRecord | null>(null)

export function usePatientRecord(patientId?: string) {
  const shared = useContext(PatientRecordContext)
  const match = shared && shared.patientId === patientId
  const local = useLocalRecord(match ? undefined : patientId)
  return match ? shared.record : local
}

function useLocalRecord(patientId?: string) {
  const [data, setData] = useState<Workflow | null>(null)
  const [loading, setLoading] = useState(Boolean(patientId))
  const [error, setError] = useState('')
  const version = useRef(0)
  const activePatient = useRef(patientId)

  const reload = useCallback(async () => {
    // An earlier patient's write may finish after the user switches records.
    if (activePatient.current !== patientId) return false
    if (!patientId) {
      setData(null)
      setLoading(false)
      return false
    }
    const current = ++version.current
    setLoading(true)
    setError('')
    try {
      const detail = await breastApi<Workflow>(
        '/workflow/patients/' + patientId
      )
      if (current !== version.current) return false
      setData(detail)
      return true
    } catch (failure) {
      if (current === version.current) {
        setError((failure as Error).message)
        const { status } = failure as { status?: number }
        if (status === 401 || status === 403 || status === 404) setData(null)
      }
      return false
    } finally {
      if (current === version.current) setLoading(false)
    }
  }, [patientId])

  useEffect(() => {
    activePatient.current = patientId
    setData(null)
    void reload()
    return () => {
      activePatient.current = undefined
      version.current++
    }
  }, [patientId, reload])

  useDirectoryActivation(() => { if (patientId) void reload() })

  function applyProfile(profile: BreastProfile) {
    setData(previous => previous?.patient.id === profile.patient_id
      ? { ...previous, profile }
      : previous)
  }

  return { data, loading, error, setError, reload, applyProfile }
}
