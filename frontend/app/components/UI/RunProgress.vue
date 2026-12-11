<!--
  MAESTRO-bench: run and trace experiments with pipelines of LLM agents.
  Copyright (C) 2025-2026 Université de Toulouse, CNRS (https://www.irit.fr/)
  Copyright (C) 2025-2026 Kosmos (https://www.kosmos-education.com/)

  This program is free software: you can redistribute it and/or modify
  it under the terms of the GNU Affero General Public License as published
  by the Free Software Foundation, either version 3 of the License, or
  (at your option) any later version.

  This program is distributed in the hope that it will be useful,
  but WITHOUT ANY WARRANTY; without even the implied warranty of
  MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
  GNU Affero General Public License for more details.

  You should have received a copy of the GNU Affero General Public License
  along with this program.  If not, see <https://www.gnu.org/licenses/>.

  SPDX-License-Identifier: AGPL-3.0-or-later
-->

<script setup lang="ts">
import type { RunState } from '~/types'

// The class of the caller (margins, alignment) belongs to the collapsing wrapper
defineOptions({ inheritAttrs: false })

// Rows a running execution has processed: a bar and the count, with the failed ones named.
// Nothing once the run is over, where the figures live with the run itself.
// Given an experiment rather than a run, it follows the run itself: each event then redraws this bar only,
// not the list it sits in
const props = defineProps<{
  run?: RunState | null
  experimentId?: number
}>()

const { runOf } = useLiveRuns()
const current = computed(() => props.run ?? (props.experimentId === undefined
  ? undefined
  : runOf(props.experimentId)))
</script>

<template>
  <!-- Collapses when the run ends, so the row it sits in doesn't lose its height in one jump -->
  <Transition name="reveal">
    <div v-if="current?.status === 'running'" v-bind="$attrs" class="reveal">
      <div class="flex items-center gap-2 text-xs text-muted tabular-nums">
        <UProgress
          :model-value="current.rows_total ? current.rows_done : null"
          :max="current.rows_total || 1"
          size="xs"
          class="w-20"
          aria-label="Rows processed"
        />
        <span>{{ current.rows_done }}<template v-if="current.rows_total"> / {{ current.rows_total }}</template></span>
        <span v-if="current.rows_failed" class="text-error">{{ current.rows_failed }} failed</span>
      </div>
    </div>
  </Transition>
</template>
