// MAESTRO-bench: run and trace experiments with pipelines of LLM agents.
// Copyright (C) 2025-2026 Université de Toulouse, CNRS (https://www.irit.fr/)
// Copyright (C) 2025-2026 Kosmos (https://www.kosmos-education.com/)
//
// This program is free software: you can redistribute it and/or modify
// it under the terms of the GNU Affero General Public License as published
// by the Free Software Foundation, either version 3 of the License, or
// (at your option) any later version.
//
// This program is distributed in the hope that it will be useful,
// but WITHOUT ANY WARRANTY; without even the implied warranty of
// MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
// GNU Affero General Public License for more details.
//
// You should have received a copy of the GNU Affero General Public License
// along with this program.  If not, see <https://www.gnu.org/licenses/>.
//
// SPDX-License-Identifier: AGPL-3.0-or-later

// Steps whose model parameters hold a value that is typed but not valid. Those values are not handed to
// the step's setup (it keeps the last valid ones), so the setup alone cannot tell: each editor says it here,
// and the step is not ready while one does. By editor, since the same step can be open in two places.
const invalidEditors = reactive(new Map<string, Set<symbol>>())

/** Whether a step's parameters are being edited with a value that is not valid */
export function stepParamsInvalid(stepKey: string): boolean {
  return (invalidEditors.get(stepKey)?.size ?? 0) > 0
}

/** Tells, for as long as the calling editor lives, whether it holds an invalid value for the step */
export function useStepParamsCheck(stepKey: MaybeRefOrGetter<string | undefined>, invalid: MaybeRefOrGetter<boolean>) {
  const editor = Symbol('stepParamsEditor')

  function set(key: string, value: boolean) {
    const editors = invalidEditors.get(key) ?? new Set<symbol>()
    if (value)
      editors.add(editor)
    else
      editors.delete(editor)
    if (editors.size > 0)
      invalidEditors.set(key, editors)
    else
      invalidEditors.delete(key)
  }

  watch([
    () => toValue(stepKey),
    () => toValue(invalid),
  ], ([key, value], previous) => {
    const previousKey = previous?.[0]
    if (previousKey && previousKey !== key)
      set(previousKey, false)
    if (key)
      set(key, value)
  }, { immediate: true })

  onScopeDispose(() => {
    const key = toValue(stepKey)
    if (key)
      set(key, false)
  })
}
