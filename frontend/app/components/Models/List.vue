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
import type { DropdownMenuItem } from '@nuxt/ui'
import type { ModelGroup } from '~/composables/useModelFilters'
import type { Model, ProviderStatus } from '~/types'

// The models, one dense row each, under a header per group (provider by default).
// Columns appear as the block gets wider (container queries, so a resized sidebar counts too).
const props = defineProps<{
  groups: readonly ModelGroup[]
  /** Draw a header per group; off for the flat list */
  grouped: boolean
  /** Groups already say which provider a row belongs to; otherwise the row has to */
  showProvider: boolean
  isCollapsed: (key: string) => boolean
  /** Whether the backend has an API key or server URL, by canonical provider key */
  providerStatus: Readonly<Record<string, ProviderStatus>>
}>()

const emit = defineEmits<{
  toggleGroup: [key: string]
  edit: [model: Model]
  toggleStatus: [model: Model]
  delete: [model: Model]
}>()

const { canEdit } = useCurrentWorkspace()
const { missingKeyAdvice } = useProviderStatus()

// Without the provider column the block needs less room for each of the others
const layout = computed(() => props.showProvider
  ? {
      grid: 'grid items-center gap-x-4 px-4 grid-cols-[minmax(0,1fr)_2.5rem_2rem] @xl:grid-cols-[minmax(0,1fr)_8rem_2.5rem_2rem] @3xl:grid-cols-[minmax(0,1fr)_8rem_4.5rem_2.5rem_2rem] @4xl:grid-cols-[minmax(0,1fr)_8rem_4.5rem_4rem_2.5rem_2rem]',
      provider: 'hidden @xl:flex',
      params: 'hidden @3xl:block',
      temperature: 'hidden @4xl:block',
    }
  : {
      grid: 'grid items-center gap-x-4 px-4 grid-cols-[minmax(0,1fr)_2.5rem_2rem] @xl:grid-cols-[minmax(0,1fr)_4.5rem_2.5rem_2rem] @3xl:grid-cols-[minmax(0,1fr)_4.5rem_4rem_2.5rem_2rem]',
      provider: 'hidden',
      params: 'hidden @xl:block',
      temperature: 'hidden @3xl:block',
    },
)

const head = 'text-xs text-muted truncate'

// Each parameter on its line, for the tooltip of the count
function paramsTitle(model: Model) {
  return model.params.length > 0
    ? model.params.map(p => formatParam(p.name, p.value)).join('\n')
    : undefined
}

function menuItems(model: Model): DropdownMenuItem[][] {
  return [
    [
      {
        label: 'Edit',
        icon: 'i-ph-pencil-simple-bold',
        onSelect: () => emit('edit', model),
      },
      {
        label: model.is_active ? 'Deactivate' : 'Activate',
        icon: 'i-ph-power-bold',
        onSelect: () => emit('toggleStatus', model),
      },
    ],
    [
      {
        label: 'Delete',
        icon: 'i-ph-trash-bold',
        color: 'error',
        onSelect: () => emit('delete', model),
      },
    ],
  ]
}

function statusOf(group: ModelGroup) {
  return group.provider ? props.providerStatus[group.provider] : undefined
}

// A key for hosted providers, a server URL for self-hosted ones (Ollama)
function statusLabel(status: ProviderStatus) {
  if (status.kind === 'url')
    return status.configured ? 'URL set' : 'No URL'
  return status.configured ? 'Key set' : 'No API key'
}

function statusIcon(status: ProviderStatus) {
  if (!status.configured)
    return 'i-ph-warning-bold'
  return status.kind === 'url'
    ? 'i-ph-hard-drives-bold'
    : 'i-ph-key-bold'
}

function statusTooltip(status: ProviderStatus) {
  const what = status.kind === 'url'
    ? 'URL'
    : 'Key'
  return status.configured
    ? `${what} found in ${status.env_var}`
    : status.kind === 'url'
      ? 'No server URL set: these models can’t run'
      : `No API key: these models can’t run. ${missingKeyAdvice.value}`
}

function summary(group: ModelGroup) {
  const inactive = group.models.length - group.activeCount
  return inactive > 0
    ? `${group.activeCount} of ${group.models.length} active`
    : `${group.models.length}`
}
</script>

<template>
  <div class="@container">
    <!-- Column labels for the eye: assistive tech gets the name of each value from the row itself -->
    <div class="h-8 border-b border-default bg-muted/60" :class="[layout.grid]" aria-hidden="true">
      <span :class="head">Model</span>
      <span :class="[head, layout.provider]">Provider</span>
      <span class="text-end" :class="[head, layout.params]">Params</span>
      <span class="text-end" :class="[head, layout.temperature]">Temp.</span>
      <span class="text-end" :class="[head]">Active</span>
      <span />
    </div>

    <div class="divide-y divide-default">
      <section
        v-for="group in groups"
        :key="group.key"
        :aria-label="grouped ? group.label : 'Models'"
      >
        <header v-if="grouped" class="flex h-9 items-center gap-2 bg-muted/40 ps-2 pe-4">
          <button
            type="button"
            class="flex h-7 min-w-0 flex-1 items-center gap-2 rounded-md px-2 text-left outline-none hover:bg-elevated/60 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-inverted"
            :aria-expanded="!isCollapsed(group.key)"
            @click="emit('toggleGroup', group.key)"
          >
            <UIcon
              name="i-ph-caret-right-bold"
              class="size-4 shrink-0 text-muted transition-transform duration-200 ease-(--ease-out) motion-reduce:transition-none"
              :class="!isCollapsed(group.key) && 'rotate-90'"
              aria-hidden="true"
            />
            <UIProviderIcon v-if="group.provider" :provider="group.provider" class="size-4" />
            <UIcon
              v-else
              :name="group.key === 'active' ? 'i-ph-check-circle-bold' : 'i-ph-prohibit-bold'"
              class="size-4 shrink-0"
              :class="group.key === 'active' ? 'text-success' : 'text-dimmed'"
              aria-hidden="true"
            />
            <span class="truncate text-sm font-medium text-highlighted">{{ group.label }}</span>
            <span class="shrink-0 text-xs text-muted tabular-nums">{{ summary(group) }}</span>
          </button>

          <!-- Can this provider be called? -->
          <UTooltip
            v-if="statusOf(group)"
            :text="statusTooltip(statusOf(group)!)"
          >
            <NuxtLink
              to="/settings"
              class="shrink-0 rounded-md outline-none focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-inverted"
            >
              <UBadge
                size="sm"
                variant="subtle"
                :color="statusOf(group)!.configured ? 'success' : 'warning'"
                :icon="statusIcon(statusOf(group)!)"
                :label="statusLabel(statusOf(group)!)"
                class="transition-colors hover:brightness-95 dark:hover:brightness-125"
              />
            </NuxtLink>
          </UTooltip>
        </header>

        <ul v-if="!grouped || !isCollapsed(group.key)" class="divide-y divide-default">
          <li
            v-for="model in group.models"
            :key="model.id"
            class="relative hover:bg-elevated/50"
          >
            <div class="h-11" :class="[layout.grid]">
              <!-- The name's button stretches over the row; the switch and menu sit above it -->
              <div class="flex min-w-0 items-baseline gap-2">
                <button
                  v-if="canEdit"
                  type="button"
                  class="min-w-0 max-w-[65%] shrink-0 truncate text-start text-sm font-medium outline-none after:absolute after:inset-0 focus-visible:after:ring-2 focus-visible:after:ring-inset focus-visible:after:ring-inverted"
                  :class="model.is_active ? 'text-highlighted' : 'text-muted'"
                  :aria-label="`Edit ${model.name}`"
                  :title="model.name"
                  @click="emit('edit', model)"
                >
                  {{ model.name }}
                </button>
                <span
                  v-else
                  class="min-w-0 max-w-[65%] shrink-0 truncate text-sm font-medium"
                  :class="model.is_active ? 'text-highlighted' : 'text-muted'"
                  :title="model.name"
                >
                  {{ model.name }}
                </span>
                <span
                  v-if="model.description"
                  class="hidden min-w-0 truncate text-xs text-muted sm:block"
                  :title="model.description"
                >
                  {{ model.description }}
                </span>
              </div>

              <span class="min-w-0 items-center gap-1.5 text-xs text-toned" :class="[layout.provider]">
                <UIProviderIcon :provider="model.provider" />
                <span class="truncate">{{ providerLabel(model.provider) }}</span>
              </span>

              <span
                class="text-end text-xs tabular-nums text-toned"
                :class="layout.params"
                :title="paramsTitle(model)"
              >
                <span class="sr-only">Parameters </span>{{ model.params.length || '—' }}
              </span>
              <span class="text-end text-xs tabular-nums text-toned" :class="layout.temperature">
                <span class="sr-only">Temperature </span>{{ model.default_temperature ?? '—' }}
              </span>

              <span class="relative z-1 flex justify-end">
                <USwitch
                  :model-value="model.is_active"
                  size="xs"
                  :disabled="!canEdit"
                  :aria-label="`${model.name} is active`"
                  @update:model-value="emit('toggleStatus', model)"
                />
              </span>

              <UDropdownMenu v-if="canEdit" :items="menuItems(model)" :content="{ align: 'end' }">
                <UButton
                  icon="i-ph-dots-three-bold"
                  color="neutral"
                  variant="ghost"
                  size="sm"
                  class="relative z-1"
                  :aria-label="`Actions for ${model.name}`"
                />
              </UDropdownMenu>
            </div>
          </li>
        </ul>
      </section>
    </div>
  </div>
</template>
