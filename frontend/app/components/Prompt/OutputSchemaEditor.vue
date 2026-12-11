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
import type { SchemaField } from '~/utils/outputSchema'

const emit = defineEmits<{
  /** What keeps the schema from being saved, null when nothing does */
  issue: [issue: string | null]
}>()

// The schema an answer must follow, edited as fields or as JSON: both stay in step.
// A schema that says more than fields can show (a minimum, an anyOf…) is edited as JSON only.
const text = defineModel<string>({ required: true })

const fields = ref<SchemaField[]>([])
// Whether the schema can be shown as fields
const asFields = ref(true)
// The text last written from the fields: the same text coming back is not read again
let written: string | null = null

function read(value: string) {
  if (!value.trim()) {
    fields.value = [
      newSchemaField(),
    ]
    asFields.value = true
    return
  }
  let read: SchemaField[] | null = null
  try {
    read = schemaToFields(JSON.parse(value))
  }
  catch {}
  asFields.value = read !== null
  if (read) {
    fields.value = read.length > 0
      ? read
      : [
          newSchemaField(),
        ]
  }
}

watch(text, (value) => {
  if (value !== written)
    read(value)
}, { immediate: true })

const view = ref<'fields' | 'json'>(asFields.value ? 'fields' : 'json')
const VIEWS = [
  { value: 'fields', label: 'Fields' },
  { value: 'json', label: 'JSON' },
] as const

function setFields(next: SchemaField[]) {
  fields.value = next
  written = formatSchema(fieldsToSchema(next))
  text.value = written
}

const issue = computed(() => {
  if (asFields.value && schemaFieldErrors(fields.value).some(e => e.name || e.values))
    return 'Fix the fields marked in red'
  return outputSchemaIssue(text.value)
})
watch(issue, value => emit('issue', value), { immediate: true })
// Shown under the JSON only: the fields show their own
const jsonIssue = computed(() => text.value.trim()
  ? outputSchemaIssue(text.value)
  : null)

// --- From an example of an answer ---

const exampleOpen = ref(false)
const example = ref('')
const exampleError = ref<string | null>(null)

function useExample() {
  const read = exampleToFields(example.value)
  if (!read || read.length === 0) {
    exampleError.value = 'Paste a JSON object, like an answer the model should give'
    return
  }
  asFields.value = true
  setFields(read)
  view.value = 'fields'
  exampleOpen.value = false
  example.value = ''
  exampleError.value = null
}

function toggleExample() {
  if (exampleOpen.value)
    closeExample()
  else
    exampleOpen.value = true
}

function closeExample() {
  exampleOpen.value = false
  exampleError.value = null
}
</script>

<template>
  <div class="flex flex-col gap-3">
    <div class="flex items-center justify-between gap-2">
      <BaseSegmented v-model="view" :items="VIEWS" label="Edit the schema as" />
      <UButton
        type="button"
        icon="i-ph-magic-wand-bold"
        color="neutral"
        variant="ghost"
        size="xs"
        :aria-expanded="exampleOpen"
        @click="toggleExample"
      >
        From example
      </UButton>
    </div>

    <div v-if="exampleOpen" class="flex flex-col gap-2 rounded-md border border-default p-3">
      <UTextarea
        v-model="example"
        placeholder="{ &quot;score&quot;: 4, &quot;reasons&quot;: [&quot;Clear&quot;, &quot;Concise&quot;], &quot;flagged&quot;: false }"
        autoresize
        :rows="4"
        autofocus
        class="w-full"
        :ui="{ base: 'font-mono text-xs' }"
        aria-label="An answer the model should give"
        @keydown.esc.stop="closeExample"
      />
      <div class="flex items-center gap-2">
        <p v-if="exampleError" class="text-xs text-error" role="alert">
          {{ exampleError }}
        </p>
        <p v-else class="text-xs text-muted">
          Each key becomes a field, its type read from the value.
        </p>
        <UButton type="button" color="neutral" variant="ghost" size="xs" class="ms-auto" @click="closeExample">
          Cancel
        </UButton>
        <UButton type="button" color="neutral" variant="soft" size="xs" :disabled="!example.trim()" @click="useExample">
          Replace the fields
        </UButton>
      </div>
    </div>

    <template v-if="view === 'fields'">
      <PromptOutputSchemaFields v-if="asFields" :model-value="fields" @update:model-value="setFields" />
      <p v-else class="flex items-start gap-1.5 text-sm text-muted">
        <UIcon name="i-ph-info-bold" class="mt-0.5 size-4 shrink-0" aria-hidden="true" />
        <span>
          This schema says more than fields can show, or is not valid yet.
          <button type="button" class="rounded-sm text-primary outline-none hover:underline focus-visible:ring-2 focus-visible:ring-inverted" @click="view = 'json'">Edit it as JSON</button>
        </span>
      </p>
    </template>

    <div v-else class="flex flex-col gap-1.5">
      <UTextarea
        v-model="text"
        autoresize
        :rows="8"
        :maxrows="24"
        spellcheck="false"
        class="w-full"
        :color="jsonIssue ? 'error' : undefined"
        :highlight="!!jsonIssue"
        :ui="{ base: 'font-mono text-xs leading-relaxed' }"
        aria-label="Output schema, as JSON Schema"
        :aria-invalid="!!jsonIssue || undefined"
      />
      <p v-if="jsonIssue" class="text-xs text-error" role="alert">
        {{ jsonIssue }}
      </p>
    </div>
  </div>
</template>
