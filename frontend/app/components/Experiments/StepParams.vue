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
import type { ModelParam, StepParam } from '~/types'
import type { ParamDraft } from '~/utils/modelParams'

// The custom parameters a step sends: each of its model's, kept, given another value or not sent,
// then any of its own. Values stay as typed until they are valid; only valid ones reach the step's setup.
const props = defineProps<{
  /** The step these are, so a value typed but not valid keeps it from being ready */
  stepKey?: string
  /** The step's model's own parameters */
  modelParams: readonly ModelParam[]
  compact?: boolean
}>()

const params = defineModel<StepParam[]>({
  default: () => [],
})

interface Override {
  /** '' keeps the model's value */
  text: string
  sent: boolean
}

const overrides = ref<Record<string, Override>>({})
const extras = ref<ParamDraft[]>([])
const modelNames = computed(() => props.modelParams.map(p => p.name))

// What was last handed to the step: a change from elsewhere (another view of the same step, a model switch) reloads the rows
let lastEmitted = ''

function load() {
  const own = new Map(params.value.map(p => [p.name, p]))
  overrides.value = Object.fromEntries(props.modelParams.map((p) => {
    const mine = own.get(p.name)
    const sent = mine?.sent !== false
    return [
      p.name,
      {
        sent,
        text: mine && sent
          ? paramText(mine.value)
          : '',
      },
    ]
  }))
  extras.value = paramDrafts(params.value.filter(p => !modelNames.value.includes(p.name) && p.sent !== false))
  lastEmitted = JSON.stringify(params.value)
}

watch(() => JSON.stringify(props.modelParams), load)
watch(params, () => {
  if (JSON.stringify(params.value) !== lastEmitted)
    load()
}, { immediate: true, deep: true })

function overrideError(param: ModelParam): string | null {
  const override = overrides.value[param.name]
  if (!override?.sent || override.text === '')
    return null
  const parsed = parseParamText(param.type, override.text)
  return parsed.ok ? null : parsed.error
}

function collect(): StepParam[] {
  const own: StepParam[] = []
  for (const param of props.modelParams) {
    const override = overrides.value[param.name]
    if (!override)
      continue
    if (!override.sent) {
      own.push({
        name: param.name,
        type: 'json',
        value: null,
        sent: false,
      })
      continue
    }
    const parsed = override.text === ''
      ? null
      : parseParamText(param.type, override.text)
    if (parsed?.ok && !sameParamValue(parsed.value, param.value))
      own.push({ name: param.name, type: param.type, value: parsed.value })
  }
  return [
    ...own,
    ...validDraftParams(extras.value, modelNames.value),
  ]
}

watch([overrides, extras], () => {
  const next = collect()
  const json = JSON.stringify(next)
  if (json === lastEmitted)
    return
  lastEmitted = json
  params.value = next
}, { deep: true })

function isChanged(param: ModelParam) {
  const override = overrides.value[param.name]
  return !!override && (!override.sent || override.text !== '')
}

// A boolean has no empty value: its switch shows the model's until the step sets its own
function shownText(param: ModelParam) {
  const text = overrides.value[param.name]?.text ?? ''
  return param.type === 'boolean' && text === ''
    ? paramText(param.value)
    : text
}

function setText(param: ModelParam, text: string) {
  overrides.value[param.name] = { sent: true, text }
}

function reset(param: ModelParam) {
  overrides.value[param.name] = { sent: true, text: '' }
}

function toggleSent(param: ModelParam) {
  const override = overrides.value[param.name]
  overrides.value[param.name] = { sent: !(override?.sent ?? true), text: '' }
}

// Invalid values are left out of the step's setup until fixed: the step is not ready meanwhile
const invalid = computed(() => props.modelParams.some(p => overrideError(p) !== null)
  || paramDraftErrors(extras.value, modelNames.value).some(e => e.name || e.value))
useStepParamsCheck(() => props.stepKey, invalid)

const changedCount = computed(() => props.modelParams.filter(isChanged).length + validDraftParams(extras.value, modelNames.value).length)
const summary = computed(() => {
  const own = props.modelParams.length === 0
    ? 'none from the model'
    : `${props.modelParams.length} from the model`
  return changedCount.value > 0
    ? `${own} · ${changedCount.value} changed here`
    : own
})

// Folded away unless the step already changes some
const open = shallowRef(changedCount.value > 0)

const rowGrid = 'grid grid-cols-[minmax(0,1fr)_minmax(0,1.3fr)_auto] items-center gap-2'
</script>

<template>
  <UCollapsible v-model:open="open" class="group/params">
    <button
      type="button"
      class="flex w-full cursor-pointer items-center gap-2 rounded-md py-1 text-start outline-none focus-visible:outline-2 focus-visible:outline-inverted"
      :class="compact ? 'text-xs' : 'text-sm'"
    >
      <UIcon name="i-ph-caret-right-bold" class="size-3.5 shrink-0 text-muted transition-transform duration-200 ease-(--ease-out) group-data-[state=open]/params:rotate-90 motion-reduce:transition-none" aria-hidden="true" />
      <span class="font-medium text-highlighted">Model parameters</span>
      <span class="truncate text-xs text-muted">{{ summary }}</span>
    </button>

    <template #content>
      <div class="flex flex-col gap-3 pt-2">
        <ul v-if="modelParams.length > 0" class="flex flex-col gap-1.5" aria-label="Parameters of the model">
          <li v-for="param in modelParams" :key="param.name" class="flex flex-col gap-1">
            <div :class="rowGrid">
              <span class="flex min-w-0 items-center gap-1.5">
                <span
                  class="truncate font-mono text-xs"
                  :class="overrides[param.name]?.sent === false ? 'text-muted line-through' : isChanged(param) ? 'text-highlighted' : 'text-toned'"
                  :title="param.name"
                >{{ param.name }}</span>
                <span v-if="isChanged(param)" class="size-1.5 shrink-0 rounded-full bg-primary" aria-hidden="true" />
              </span>

              <span v-if="overrides[param.name]?.sent === false" class="flex h-7 items-center text-xs text-muted">
                Not sent
              </span>
              <ModelsParamValueInput
                v-else
                :model-value="shownText(param)"
                :type="param.type"
                :placeholder="paramText(param.value)"
                :invalid="!!overrideError(param)"
                :label="`Value of ${param.name} for this step`"
                @update:model-value="(text: string) => setText(param, text)"
              />

              <span class="flex items-center">
                <UTooltip v-if="isChanged(param) && overrides[param.name]?.sent !== false" text="Use the model's value">
                  <UButton
                    icon="i-ph-arrow-counter-clockwise-bold"
                    color="neutral"
                    variant="ghost"
                    size="xs"
                    :aria-label="`Use the model's value of ${param.name}`"
                    @click="reset(param)"
                  />
                </UTooltip>
                <UTooltip :text="overrides[param.name]?.sent === false ? 'Send it again' : 'Don\'t send it'">
                  <UButton
                    :icon="overrides[param.name]?.sent === false ? 'i-ph-arrow-counter-clockwise-bold' : 'i-ph-prohibit-bold'"
                    color="neutral"
                    variant="ghost"
                    size="xs"
                    :aria-label="overrides[param.name]?.sent === false ? `Send ${param.name} again` : `Don't send ${param.name}`"
                    @click="toggleSent(param)"
                  />
                </UTooltip>
              </span>
            </div>
            <p v-if="overrideError(param)" class="text-xs text-error" role="alert">
              {{ overrideError(param) }}
            </p>
          </li>
        </ul>

        <ModelsParamsEditor
          v-model="extras"
          :taken-names="modelNames"
          :empty-text="modelParams.length > 0 ? 'Add one only this step sends.' : 'The model sends none. Add one only this step sends.'"
        />
      </div>
    </template>
  </UCollapsible>
</template>
