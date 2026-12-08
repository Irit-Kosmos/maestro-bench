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
import type { NoteKind } from '~/types'
import { apiErrorMessage } from '~/composables/useAnalyses'

// The journal of an item or a study: a place to write a note, then the notes, newest first.
// What is written here is kept with the item and shows up in every study that holds it.
const props = defineProps<{
  kind: NoteKind
  itemId: number
  /** The thing is read-only (an archived study): the notes can be read, not written */
  readonly?: boolean
}>()

const emit = defineEmits<{
  /** A note was added, edited or deleted, which a study's timeline shows too */
  changed: []
}>()

const { notes, pending, error, refreshNotes, addNote } = useNotes(() => props.kind, () => props.itemId)
const { canEdit } = useCurrentWorkspace()
const { fail } = useStandardToast()

const writable = computed(() => canEdit.value && !props.readonly)

const draft = ref('')
// The editor is heavy (one ProseMirror each): the page shows a box that looks like it, and mounts the editor once
// the pointer comes over it. The click then lands in an editor already in place: one created under the click
// takes it as a selection of its empty line. From the keyboard, it opens with the cursor in it
const composing = shallowRef(false)
const focusOnOpen = shallowRef(false)

function compose({ focus = false } = {}) {
  focusOnOpen.value ||= focus
  composing.value = true
}
const adding = ref(false)
const filled = computed(() => draft.value.trim().length > 0)

async function add() {
  if (!filled.value || adding.value)
    return
  adding.value = true
  try {
    await addNote(draft.value)
    draft.value = ''
    emit('changed')
  }
  catch (e) {
    fail('Couldn’t add the note', apiErrorMessage(e))
  }
  finally {
    adding.value = false
  }
}

function onEntryChanged() {
  refreshNotes()
  emit('changed')
}

function onKeydown(event: KeyboardEvent) {
  if (event.key === 'Enter' && (event.metaKey || event.ctrlKey)) {
    event.preventDefault()
    add()
  }
}
</script>

<template>
  <div class="flex flex-col gap-3">
    <div
      v-if="writable"
      class="rounded-lg border border-default bg-default focus-within:ring-2 focus-within:ring-inverted"
      @keydown="onKeydown"
      @pointerenter="compose()"
    >
      <div class="min-h-20 px-3 pt-2">
        <NotesEditor v-if="composing" v-model="draft" :autofocus="focusOnOpen ? 'end' : false" placeholder="Write a note… type / for blocks" />
        <button
          v-else
          type="button"
          class="flex min-h-18 w-full cursor-text items-start text-start text-sm leading-6 text-dimmed outline-none"
          @mousedown.prevent="compose({ focus: true })"
          @focus="compose({ focus: true })"
        >
          Write a note… type / for blocks
        </button>
      </div>
      <div class="flex items-center justify-between gap-2 px-3 pb-2">
        <span class="text-xs text-muted">
          <BaseKbd value="meta" /> <BaseKbd value="enter" /> to add
        </span>
        <UButton color="neutral" size="sm" :loading="adding" :disabled="!filled" @click="add">
          Add note
        </UButton>
      </div>
    </div>

    <BaseLoadingState v-if="pending && !notes.length" />
    <BaseErrorState v-else-if="error && !notes.length" @retry="refreshNotes()" />
    <template v-else>
      <NotesEntry
        v-for="note in notes"
        :key="note.id"
        :note="note"
        :readonly="readonly"
        @changed="onEntryChanged"
      />
      <p v-if="!notes.length" class="text-sm text-muted">
        {{ writable ? 'No notes yet. Write down what you notice, what you decided and why.' : 'No notes yet.' }}
      </p>
    </template>
  </div>
</template>
