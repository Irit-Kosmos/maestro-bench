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
import type { ParamType } from '~/types'
import type { ParamDraft } from '~/utils/modelParams'

// The custom parameters of a model, one dense row each: a name (any, as the provider spells it), a type
// and a value. Rows stay as typed until they are valid; an empty one is dropped.
const props = defineProps<{
  /** Names set elsewhere, which a row cannot take too (a step's model's own parameters) */
  takenNames?: readonly string[]
  /** Said when there is no row; nothing by default, the add button says enough */
  emptyText?: string
}>()

const drafts = defineModel<ParamDraft[]>({ required: true })

const errors = computed(() => paramDraftErrors(drafts.value, props.takenNames))

// A new row takes the focus, so its name can be typed right away
const focusKey = shallowRef<number | null>(null)

function update(key: number, change: Partial<ParamDraft>) {
  drafts.value = drafts.value.map(d => d.key === key
    ? {
        ...d,
        ...change,
      }
    : d)
}

function setType(draft: ParamDraft, type: ParamType) {
  // A boolean has no empty value: the switch starts off
  const text = type === 'boolean'
    ? (draft.text === 'true'
        ? 'true'
        : 'false')
    : draft.text
  update(draft.key, { type, text })
}

function add() {
  const draft = newParamDraft()
  drafts.value = [...drafts.value, draft]
  focusKey.value = draft.key
}

function remove(key: number) {
  drafts.value = drafts.value.filter(d => d.key !== key)
}

const rowGrid = 'grid grid-cols-[minmax(0,1.2fr)_6.5rem_minmax(0,1fr)_1.75rem] items-start gap-2'
</script>

<template>
  <div class="flex flex-col gap-1.5">
    <div v-if="drafts.length > 0" :class="rowGrid" class="text-xs text-muted" aria-hidden="true">
      <span>Name</span>
      <span>Type</span>
      <span>Value</span>
      <span />
    </div>

    <ul v-if="drafts.length > 0" class="flex flex-col gap-1.5">
      <li v-for="(draft, index) in drafts" :key="draft.key" class="flex flex-col gap-1">
        <div :class="rowGrid">
          <UInput
            :model-value="draft.name"
            placeholder="reasoning_effort"
            size="sm"
            autocomplete="off"
            spellcheck="false"
            :autofocus="draft.key === focusKey"
            :color="errors[index]?.name ? 'error' : undefined"
            :highlight="!!errors[index]?.name"
            :ui="{ base: 'font-mono text-xs' }"
            class="w-full"
            :aria-label="`Name of parameter ${index + 1}`"
            :aria-invalid="!!errors[index]?.name || undefined"
            @update:model-value="(name: string) => update(draft.key, { name })"
          />

          <USelect
            :model-value="draft.type"
            :items="PARAM_TYPES"
            size="sm"
            class="w-full"
            :aria-label="`Type of ${draft.name || `parameter ${index + 1}`}`"
            @update:model-value="(type: ParamType) => setType(draft, type)"
          />

          <ModelsParamValueInput
            :model-value="draft.text"
            :type="draft.type"
            :invalid="!!errors[index]?.value"
            :label="`Value of ${draft.name || `parameter ${index + 1}`}`"
            @update:model-value="(text: string) => update(draft.key, { text })"
          />

          <UButton
            icon="i-ph-x-bold"
            color="neutral"
            variant="ghost"
            size="sm"
            :aria-label="`Remove ${draft.name || `parameter ${index + 1}`}`"
            @click="remove(draft.key)"
          />
        </div>
        <p v-if="errors[index]?.name || errors[index]?.value" class="text-xs text-error" role="alert">
          {{ [errors[index]?.name, errors[index]?.value].filter(Boolean).join(' · ') }}
        </p>
      </li>
    </ul>

    <p v-else-if="emptyText" class="text-xs text-muted">
      {{ emptyText }}
    </p>

    <UButton
      icon="i-ph-plus-bold"
      color="neutral"
      variant="outline"
      size="sm"
      class="self-start"
      @click="add"
    >
      Add parameter
    </UButton>
  </div>
</template>
