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
import type { FieldType, ItemType, SchemaField } from '~/utils/outputSchema'

// The fields of an output schema, one dense row each; a field's own fields follow it, indented.
// Enter adds a field after the row, ⌫ on an empty name removes it, Tab walks the row.
const fields = defineModel<SchemaField[]>({ required: true })

const errors = computed(() => schemaFieldErrors(fields.value))

const typeItems = FIELD_TYPES.map(type => ({ label: type, value: type }))
const itemItems = ITEM_TYPES.map(type => ({
  label: type === 'object'
    ? 'objects'
    : type,
  value: type,
}))

// The name to focus once the rows are drawn again, by the field's key
const nameInputs = new Map<number, HTMLInputElement>()
const focusKey = shallowRef<number | null>(null)

function setNameInput(key: number, el: unknown) {
  const input = (el as { inputRef?: HTMLInputElement } | null)?.inputRef
  if (input)
    nameInputs.set(key, input)
  else
    nameInputs.delete(key)
}

watch(focusKey, async (key) => {
  if (key === null)
    return
  await nextTick()
  nameInputs.get(key)?.focus()
  focusKey.value = null
}, { flush: 'post' })

function update(key: number, change: Partial<SchemaField>) {
  fields.value = fields.value.map(f => f.key === key
    ? {
        ...f,
        ...change,
      }
    : f)
}

// A field that no longer holds fields loses the ones it had
function replace(index: number, change: Partial<SchemaField>) {
  const next = {
    ...fields.value[index]!,
    ...change,
  }
  const end = fieldsEnd(fields.value, index)
  const kept = hasFields(next)
    ? fields.value.slice(index + 1, end)
    : []
  fields.value = [
    ...fields.value.slice(0, index),
    next,
    ...kept,
    ...fields.value.slice(end),
  ]
}

function insert(at: number, depth: number) {
  const field = newSchemaField(depth)
  fields.value = [
    ...fields.value.slice(0, at),
    field,
    ...fields.value.slice(at),
  ]
  focusKey.value = field.key
}

/** A field next to this one, after its own fields */
function addAfter(index: number) {
  insert(fieldsEnd(fields.value, index), fields.value[index]!.depth)
}

/** A field of this object (or of each item of this list), after its last one */
function addInside(index: number) {
  insert(fieldsEnd(fields.value, index), fields.value[index]!.depth + 1)
}

function remove(index: number) {
  fields.value = [
    ...fields.value.slice(0, index),
    ...fields.value.slice(fieldsEnd(fields.value, index)),
  ]
}

function onNameKeydown(event: KeyboardEvent, index: number) {
  const field = fields.value[index]!
  if (event.key === 'Enter' && !event.metaKey && !event.ctrlKey && !event.isComposing) {
    event.preventDefault()
    if (hasFields(field) && fieldsEnd(fields.value, index) === index + 1)
      addInside(index)
    else
      addAfter(index)
  }
  else if (event.key === 'Backspace' && field.name === '' && fieldsEnd(fields.value, index) === index + 1) {
    event.preventDefault()
    const previous = fields.value[index - 1]
    remove(index)
    focusKey.value = previous?.key ?? fields.value[0]?.key ?? null
  }
}

// Enter anywhere else in a row adds the next field too: inside the builder it never saves the version
// (⌘↵ still does, caught by the form before it gets here)
function onRowKeydown(event: KeyboardEvent, index: number) {
  if (event.key === 'Enter' && !event.metaKey && !event.ctrlKey && !event.isComposing) {
    event.preventDefault()
    addAfter(index)
  }
}

// After the last field of an object (or list of objects): the button that adds one more there
const addHere = computed(() => {
  const after = new Map<number, SchemaField[]>()
  fields.value.forEach((field, index) => {
    if (!hasFields(field))
      return
    const end = fieldsEnd(fields.value, index) - 1
    const owner = fields.value[end]!.key
    after.set(owner, [
      ...(after.get(owner) ?? []),
      field,
    ])
  })
  return after
})

function containerIndex(field: SchemaField) {
  return fields.value.findIndex(f => f.key === field.key)
}

const rowGrid = 'grid grid-cols-[minmax(0,1fr)_6.5rem_4rem_minmax(0,1.4fr)_1.75rem] items-center gap-2'
const indent = (depth: number) => ({ paddingInlineStart: `${depth * 1.25}rem` })
</script>

<template>
  <div class="flex flex-col">
    <div :class="rowGrid" class="pb-1.5 text-xs text-muted" aria-hidden="true">
      <span>Name</span>
      <span>Type</span>
      <span class="text-center">Optional</span>
      <span>Description</span>
      <span />
    </div>

    <ul class="flex flex-col">
      <template v-for="(field, index) in fields" :key="field.key">
        <li class="flex flex-col gap-1 py-1">
          <div :class="rowGrid">
            <div class="flex min-w-0 items-center gap-1" :style="indent(field.depth)">
              <UIcon v-if="field.depth > 0" name="i-ph-arrow-elbow-down-right" class="size-3.5 shrink-0 text-dimmed" aria-hidden="true" />
              <UInput
                :ref="(el: unknown) => setNameInput(field.key, el)"
                :model-value="field.name"
                placeholder="field_name"
                size="sm"
                autocomplete="off"
                spellcheck="false"
                :color="errors[index]?.name ? 'error' : undefined"
                :highlight="!!errors[index]?.name"
                :ui="{ base: 'font-mono text-xs' }"
                class="min-w-0 flex-1"
                :aria-label="`Name of field ${index + 1}`"
                :aria-invalid="!!errors[index]?.name || undefined"
                @update:model-value="(name: string) => update(field.key, { name })"
                @keydown="onNameKeydown($event, index)"
              />
            </div>

            <USelect
              :model-value="field.type"
              :items="typeItems"
              size="sm"
              class="w-full"
              :ui="{ base: 'font-mono text-xs' }"
              :aria-label="`Type of ${field.name || `field ${index + 1}`}`"
              @update:model-value="(type: FieldType) => replace(index, { type })"
            />

            <div class="flex justify-center">
              <UCheckbox
                :model-value="field.optional"
                :aria-label="`${field.name || `Field ${index + 1}`} may be left empty`"
                @update:model-value="(optional: boolean | 'indeterminate') => update(field.key, { optional: optional === true })"
              />
            </div>

            <div class="flex min-w-0 items-center gap-1.5">
              <template v-if="field.type === 'array'">
                <span class="text-xs text-muted">of</span>
                <USelect
                  :model-value="field.items"
                  :items="itemItems"
                  size="sm"
                  class="w-24 shrink-0"
                  :ui="{ base: 'font-mono text-xs' }"
                  :aria-label="`What ${field.name || `field ${index + 1}`} lists`"
                  @update:model-value="(items: ItemType) => replace(index, { items })"
                />
              </template>
              <UInput
                v-if="field.type === 'enum'"
                :model-value="field.values"
                placeholder="good, average, poor"
                size="sm"
                autocomplete="off"
                :color="errors[index]?.values ? 'error' : undefined"
                :highlight="!!errors[index]?.values"
                :ui="{ base: 'font-mono text-xs' }"
                class="min-w-0 flex-1"
                :aria-label="`Values of ${field.name || `field ${index + 1}`}`"
                @update:model-value="(values: string) => update(field.key, { values })"
                @keydown="onRowKeydown($event, index)"
              />
              <UInput
                v-else
                :model-value="field.description"
                placeholder="What it holds, for the model"
                size="sm"
                autocomplete="off"
                class="min-w-0 flex-1"
                :aria-label="`Description of ${field.name || `field ${index + 1}`}`"
                @update:model-value="(description: string) => update(field.key, { description })"
                @keydown="onRowKeydown($event, index)"
              />
            </div>

            <UButton
              icon="i-ph-x-bold"
              color="neutral"
              variant="ghost"
              size="sm"
              :aria-label="`Remove ${field.name || `field ${index + 1}`}`"
              @click="remove(index)"
            />
          </div>
          <p v-if="errors[index]?.name || errors[index]?.values" class="text-xs text-error" role="alert" :style="indent(field.depth)">
            {{ [errors[index]?.name, errors[index]?.values].filter(Boolean).join(' · ') }}
          </p>
        </li>

        <!-- Closing the objects (and lists of objects) whose last field this is, innermost first -->
        <li
          v-for="owner in [...(addHere.get(field.key) ?? [])].reverse()"
          :key="`add-${owner.key}`"
          class="py-0.5"
          :style="indent(owner.depth + 1)"
        >
          <UButton
            icon="i-ph-plus-bold"
            color="neutral"
            variant="ghost"
            size="xs"
            class="text-muted"
            @click="addInside(containerIndex(owner))"
          >
            Add field to <span class="font-mono">{{ owner.name || (owner.type === 'array' ? 'each item' : 'object') }}</span>
          </UButton>
        </li>
      </template>
    </ul>

    <div class="mt-2 flex flex-wrap items-center justify-between gap-2">
      <UButton
        icon="i-ph-plus-bold"
        color="neutral"
        variant="outline"
        size="sm"
        @click="insert(fields.length, 0)"
      >
        Add field
      </UButton>
      <p class="flex items-center gap-1 text-xs text-muted">
        <BaseKbd value="enter" /> new field
        <span aria-hidden="true">·</span>
        <BaseKbd value="⌫" /> on an empty name removes it
      </p>
    </div>
  </div>
</template>
