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
import type { JsonValue, ParamType } from '~/types'

// The values a parameter variation runs: the current one, locked, then the ones added. A value is typed in,
// read by the parameter's type when the model gives it one, else as JSON when it reads as JSON
// (4096, true, {"type": "adaptive"}) and as text otherwise.
const props = defineProps<{
  /** The parameter, for labels */
  name: string
  /** What the current setup sends; undefined when it sends none */
  base: JsonValue | undefined
  /** The parameter's type, when the model gives it one */
  type?: ParamType
}>()

const extras = defineModel<JsonValue[]>({ required: true })

const draft = shallowRef('')

const parsed = computed(() => {
  if (draft.value.trim() === '')
    return null
  return props.type
    ? parseParamText(props.type, draft.value)
    : {
        ok: true as const,
        value: inferParamValue(draft.value),
      }
})

function taken(value: JsonValue) {
  return (props.base !== undefined && sameParamValue(value, props.base))
    || extras.value.some(v => sameParamValue(v, value))
}

const error = computed(() => {
  if (!parsed.value)
    return null
  if (!parsed.value.ok)
    return parsed.value.error
  return taken(parsed.value.value)
    ? 'Already in the list'
    : null
})

function commit() {
  if (!parsed.value?.ok || error.value)
    return
  extras.value = [...extras.value, parsed.value.value]
  draft.value = ''
}

// Leaving the field keeps a valid value instead of dropping it
function onBlur() {
  if (error.value === null)
    commit()
}

function remove(index: number) {
  extras.value = extras.value.filter((_, i) => i !== index)
}
</script>

<template>
  <div class="flex min-w-0 flex-col gap-1">
    <div class="flex min-w-0 flex-wrap items-center gap-1.5">
      <UTooltip :text="base === undefined ? 'The current setup does not send it: every run sets it' : 'Current setup: always run'">
        <span class="inline-flex h-7 max-w-48 items-center gap-1 rounded-md bg-elevated px-2 text-sm text-toned">
          <UIcon name="i-ph-lock-simple-bold" class="size-3.5 shrink-0 text-dimmed" aria-hidden="true" />
          <span v-if="base === undefined" class="text-muted">Not sent</span>
          <span v-else class="truncate font-mono text-xs">{{ paramText(base) }}</span>
        </span>
      </UTooltip>

      <span
        v-for="(value, index) in extras"
        :key="paramText(value)"
        class="inline-flex h-7 max-w-48 items-center gap-0.5 rounded-md border border-default pl-2 pr-0.5"
      >
        <span class="truncate font-mono text-xs">{{ paramText(value) }}</span>
        <UButton
          icon="i-ph-x-bold"
          color="neutral"
          variant="link"
          size="xs"
          :aria-label="`Remove ${name} = ${paramText(value)}`"
          @click="remove(index)"
        />
      </span>

      <UInput
        v-model="draft"
        size="sm"
        :placeholder="type === 'json' ? '{&quot;type&quot;: &quot;adaptive&quot;}' : type === 'integer' || type === 'number' ? '4096' : 'Another value'"
        autocomplete="off"
        spellcheck="false"
        class="w-36"
        :ui="{ base: 'font-mono text-xs' }"
        :color="error ? 'error' : undefined"
        :highlight="!!error"
        :aria-label="`Value of ${name} to add`"
        @keydown.enter.prevent="commit"
        @blur="onBlur"
      />
    </div>
    <p v-if="error" class="text-xs text-error">
      {{ error }}
    </p>
  </div>
</template>
