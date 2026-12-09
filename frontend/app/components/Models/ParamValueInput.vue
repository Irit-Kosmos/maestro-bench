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

// The value of a custom parameter, typed in as text: a switch for a boolean, code for anything else.
const props = defineProps<{
  type: ParamType
  /** Shown while empty, such as the model's own value under a step's */
  placeholder?: string
  invalid?: boolean
  label: string
}>()

const text = defineModel<string>({ required: true })

const PLACEHOLDERS: Record<ParamType, string> = {
  string: 'high',
  integer: '4096',
  number: '0.9',
  boolean: '',
  json: '{"type": "adaptive"}',
}

const checked = computed({
  get: () => text.value === 'true',
  set: (value: boolean) => { text.value = String(value) },
})
</script>

<template>
  <div v-if="type === 'boolean'" class="flex h-7 items-center">
    <USwitch v-model="checked" size="sm" :aria-label="label" />
    <span class="ms-2 font-mono text-xs text-toned">{{ checked ? 'true' : 'false' }}</span>
  </div>
  <UInput
    v-else
    v-model="text"
    :inputmode="type === 'integer' ? 'numeric' : type === 'number' ? 'decimal' : undefined"
    :placeholder="props.placeholder ?? PLACEHOLDERS[type]"
    size="sm"
    autocomplete="off"
    spellcheck="false"
    :color="invalid ? 'error' : undefined"
    :highlight="invalid"
    :ui="{ base: 'font-mono text-xs' }"
    class="w-full"
    :aria-label="label"
    :aria-invalid="invalid || undefined"
  />
</template>
