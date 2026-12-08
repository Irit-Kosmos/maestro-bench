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
import type { ParamDraft } from '~/utils/modelParams'

export interface ModelFormValues {
  name: string
  provider: string
  description: string
  supports_temperature: boolean
  default_temperature: number | null
  /** Custom parameters as typed: read with draftParams */
  params: ParamDraft[]
  is_active: boolean
}

// The fields of a model, shared by "New model" and "Edit model"
defineProps<{
  /** Example name shown in the empty field */
  namePlaceholder?: string
}>()

const form = defineModel<ModelFormValues>({ required: true })

// A model that takes no temperature keeps no default one
watch(() => form.value.supports_temperature, (supported) => {
  if (!supported)
    form.value.default_temperature = null
})

const { lacksCredentials, missingKeyAdvice } = useProviderStatus()
const { isOwner } = useCurrentWorkspace()
</script>

<template>
  <div class="flex flex-col gap-4">
    <div class="grid grid-cols-1 gap-4 sm:grid-cols-[minmax(0,1fr)_12rem]">
      <UFormField label="Name" required>
        <UInput
          v-model="form.name"
          :placeholder="namePlaceholder"
          required
          autocomplete="off"
          class="w-full"
        />
      </UFormField>

      <UFormField label="Provider" required>
        <ModelsProviderSelect v-model="form.provider" class="w-full" />
      </UFormField>

      <p v-if="lacksCredentials(form.provider)" class="-mt-2 flex items-start gap-1.5 text-xs text-warning sm:col-span-2">
        <UIcon name="i-ph-warning-bold" class="mt-0.5 size-3.5 shrink-0" aria-hidden="true" />
        <span>
          No API key for {{ providerMeta(form.provider).label }}: runs with this model will fail.
          <NuxtLink v-if="isOwner" to="/settings" class="underline underline-offset-2">Add one in Settings.</NuxtLink>
          <template v-else>{{ missingKeyAdvice }}</template>
        </span>
      </p>

      <UFormField label="Description" class="sm:col-span-2">
        <UTextarea
          v-model="form.description"
          placeholder="What it is good at, when to pick it…"
          :rows="2"
          autoresize
          class="w-full"
        />
      </UFormField>
    </div>

    <!-- What is sent to the provider: a label column, each control right next to its label -->
    <div class="grid grid-cols-[6.5rem_minmax(0,1fr)] items-start gap-x-4 gap-y-3 border-t border-default pt-4">
      <span id="model-temperature-label" class="flex h-8 items-center text-sm font-medium text-highlighted">Temperature</span>
      <div class="flex h-8 items-center gap-3">
        <USwitch
          v-model="form.supports_temperature"
          size="sm"
          aria-label="The model takes a temperature"
        />
        <UInput
          v-if="form.supports_temperature"
          v-model="form.default_temperature"
          type="number"
          step="0.1"
          min="0"
          max="2"
          placeholder="Default"
          size="sm"
          class="w-24"
          :ui="{ base: 'tabular-nums' }"
          aria-labelledby="model-temperature-label"
        />
        <span v-else class="text-sm text-muted">Not sent</span>
      </div>

      <!-- On the line of the editor's first one: its column headings, else its add button -->
      <span class="flex items-center text-sm font-medium text-highlighted" :class="form.params.length > 0 ? 'h-4' : 'h-8'">Parameters</span>
      <ModelsParamsEditor v-model="form.params" />
    </div>
  </div>
</template>
