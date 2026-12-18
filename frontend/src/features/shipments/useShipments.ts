import { useMutation, useQueryClient } from '@tanstack/react-query'
import { getListShipmentsQueryKey, useListShipments } from '../../api/generated/api'

/** The caller's shipments, read again every 15 seconds while the page is open. */
export function useShipments() {
  return useListShipments(undefined, { query: { refetchInterval: 15_000 } })
}

/** Runs one change to a shipment, then reads the list again. */
export function useShipmentChange() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (change: () => Promise<unknown>) => change(),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: getListShipmentsQueryKey() }),
  })
}
