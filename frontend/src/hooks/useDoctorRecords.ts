import { useEffect, useState } from 'react'
import type { BreastCase } from '../services/breastApi'
import { loadDoctorRecord, type DoctorRecord } from '../services/doctorWorklist'

// One batch per roster refresh, shared by every retained doctor section.
export function useDoctorRecords(patients: BreastCase[], enabled: boolean) {
  const [records, setRecords] = useState<DoctorRecord[]>([])
  const [failed, setFailed] = useState<string[]>([])
  const [loading, setLoading] = useState(false)
  useEffect(() => {
    if (!enabled) {
      setRecords([])
      setFailed([])
      setLoading(false)
      return
    }
    let current = true
    setLoading(true)
    // Retained sections must keep their height during background refresh.
    // Clearing rows here makes the next section jump under the viewport and
    // can oscillate the active route as each section refreshes on activation.
    setRecords(previous => previous.filter(row => patients.some(patient => patient.id === row.id)))
    setFailed([])
    void (async () => {
      const good: DoctorRecord[] = [], bad: string[] = []
      // Bound requests and discard old results after navigation or account changes.
      for (let offset = 0; offset < patients.length; offset += 4) {
        const batch = patients.slice(offset, offset + 4)
        const responses = await Promise.allSettled(batch.map(p => loadDoctorRecord(p.id)))
        if (!current) return
        responses.forEach((response, i) => response.status === 'fulfilled'
          ? good.push({ id: batch[i].id, record: response.value }) : bad.push(batch[i].id))
      }
      if (current) { setRecords(good); setFailed(bad); setLoading(false) }
    })()
    return () => { current = false }
  }, [patients, enabled])
  return { records, failed, loading }
}
