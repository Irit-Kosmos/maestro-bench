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
import type { CreateDatasetForm, Dataset } from '~/types'
import type { FilterSpec } from '~/utils/filters'
import type { SortSpec } from '~/utils/sorts'
import { authorFilter, dateFilter } from '~/utils/filterSpecs'
import { dateSort, nameSort, textSort } from '~/utils/sortSpecs'

// Page meta
definePageMeta({
  title: 'Datasets',
})

// Fetch data directly in the page
const { data: datasets, pending, error, refresh } = await useMyLazyFetch<Dataset[]>('/datasets')

// Composables
const { createDataset, deleteDataset } = useDatasets()
const { showCreateSuccess, showCreateError, showDeleteSuccess, showDeleteError } = useStandardToast()

// Page meta
useSeoMeta({
  title: 'Datasets',
  description: 'Manage your datasets and data sources for AI agent experiments.',
})

// State
const isSubmitting = ref(false)
const showCreateModal = ref(false)
const showEditModal = ref(false)
const datasetToEdit = ref<Dataset | null>(null)
const showDeleteModal = ref(false)
const isDeleting = ref(false)
const datasetToDelete = ref<Dataset | null>(null)

// Table configuration
const columns = [
  {
    key: 'name',
    label: 'Dataset',
  },
  {
    key: 'description',
    label: 'Description',
  },
  {
    key: 'created_at',
    label: 'Created',
  },
]

const filters: FilterSpec<Dataset>[] = [
  authorFilter(dataset => dataset.author),
  dateFilter(dataset => dataset.created_at),
]

const sorts: SortSpec<Dataset>[] = [
  nameSort(dataset => dataset.name, 'Dataset'),
  textSort('description', 'Description', 'i-ph-text-align-left-bold', dataset => dataset.description),
  dateSort(dataset => dataset.created_at),
]

const actions = [
  {
    label: 'Open',
    icon: 'i-ph-arrow-up-right-bold',
    handler: (dataset: Dataset) => handleViewDataset(dataset.id),
  },
  {
    label: 'Edit',
    icon: 'i-ph-pencil-simple-bold',
    requires: 'editor' as const,
    handler: (dataset: Dataset) => startEditing(dataset),
  },
  {
    label: 'Delete',
    icon: 'i-ph-trash-bold',
    variant: 'ghost' as const,
    color: 'error' as const,
    requires: 'editor' as const,
    handler: (dataset: Dataset) => confirmDelete(dataset),
  },
]

// Handlers
async function handleCreateDataset(formData: CreateDatasetForm) {
  isSubmitting.value = true

  try {
    const result = await createDataset(formData)

    if (result.success) {
      showCreateSuccess('Dataset')
      showCreateModal.value = false
      // Refresh the datasets list
      await refresh()
    }
    else {
      showCreateError('Dataset', typeof result.error === 'string'
        ? result.error
        : undefined)
    }
  }
  catch (error) {
    showCreateError('Dataset', error instanceof Error
      ? error.message
      : undefined)
  }
  finally {
    isSubmitting.value = false
  }
}

async function handleViewDataset(id: number) {
  await navigateTo(`/datasets/${id}`)
}

function startEditing(dataset: Dataset) {
  datasetToEdit.value = dataset
  showEditModal.value = true
}

function confirmDelete(dataset: Dataset) {
  datasetToDelete.value = dataset
  showDeleteModal.value = true
}

async function handleDeleteDataset() {
  if (!datasetToDelete.value)
    return

  isDeleting.value = true
  try {
    const result = await deleteDataset(datasetToDelete.value.id)

    if (result.success) {
      showDeleteSuccess('Dataset')
      showDeleteModal.value = false
      await refresh()
    }
    else {
      showDeleteError('Dataset', typeof result.error === 'string'
        ? result.error
        : undefined)
    }
  }
  finally {
    isDeleting.value = false
  }
}

function handleRefresh() {
  refresh()
}

function handleCreateClick() {
  showCreateModal.value = true
}

useCreateFromQuery(handleCreateClick)
</script>

<template>
  <BasePageContent
    fill
    :loading="pending && !datasets"
    :error="!datasets && !!error"
    :error-kind="fetchErrorKind(error)"
    @retry="refresh()"
  >
    <template #before-content>
      <UIGuardedButton
        color="neutral"
        variant="soft"
        icon="i-ph-plus-bold"
        size="sm"
        @click="handleCreateClick"
      >
        New dataset
      </UIGuardedButton>
    </template>

    <!-- Datasets List -->
    <div v-if="datasets && datasets.length > 0" class="flex flex-col flex-1 min-h-0">
      <BaseDataTable
        fill
        :data="datasets"
        :columns="columns"
        :filters="filters"
        :sorts="sorts"
        :actions="actions"
        :loading="pending"
        :row-to="(dataset: Dataset) => `/datasets/${dataset.id}`"
        item-name="dataset"
        searchable
        @refresh="handleRefresh"
      >
        <!-- Custom cell for created_at -->
        <template #created_at-cell="{ row }">
          <UIAuthorDate :date="row.original.created_at" :person="row.original.author" />
        </template>
      </BaseDataTable>
    </div>

    <!-- Empty State -->
    <BaseEmptyState
      v-else-if="!pending"
      title="No datasets yet"
      message="Upload a CSV or JSON file. Each row becomes one input for your experiments."
      icon="i-ph-database-bold"
      action-label="New dataset"
      action-requires="editor"
      @action="handleCreateClick"
    />

    <!-- Create Dataset Modal -->
    <DatasetsCreateDatasetModal
      v-model:open="showCreateModal"
      :loading="isSubmitting"
      @submit="handleCreateDataset"
    />

    <DatasetsEditDatasetModal
      v-model:open="showEditModal"
      :dataset="datasetToEdit"
      @saved="refresh()"
    />

    <!-- Delete Confirmation Modal -->
    <BaseConfirmDialog
      v-model:open="showDeleteModal"
      title="Delete dataset?"
      :message="`“${datasetToDelete?.name}” and its file are removed. This can’t be undone.`"
      confirm-label="Delete"
      variant="error"
      :loading="isDeleting"
      @after-leave="datasetToDelete = null"
      @confirm="handleDeleteDataset"
    />
  </BasePageContent>
</template>
