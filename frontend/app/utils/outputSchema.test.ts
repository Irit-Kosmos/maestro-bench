// MAESTRO-bench: run and trace experiments with pipelines of LLM agents.
// Copyright (C) 2025-2026 Université de Toulouse, CNRS (https://www.irit.fr/)
// Copyright (C) 2025-2026 Kosmos (https://www.kosmos-education.com/)
//
// This program is free software: you can redistribute it and/or modify
// it under the terms of the GNU Affero General Public License as published
// by the Free Software Foundation, either version 3 of the License, or
// (at your option) any later version.
//
// This program is distributed in the hope that it will be useful,
// but WITHOUT ANY WARRANTY; without even the implied warranty of
// MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
// GNU Affero General Public License for more details.
//
// You should have received a copy of the GNU Affero General Public License
// along with this program.  If not, see <https://www.gnu.org/licenses/>.
//
// SPDX-License-Identifier: AGPL-3.0-or-later

import { describe, expect, it } from 'vitest'
import { exampleToFields, fieldsEnd, fieldsToSchema, newSchemaField, outputSchemaIssue, schemaFieldErrors, schemaPaths, schemaToFields } from './outputSchema'

const GRADE = {
  type: 'object',
  properties: {
    score: { type: 'integer', description: 'From 0 to 5' },
    level: {
      type: 'string',
      enum: ['A1', 'B2'],
    },
    reasons: {
      type: 'array',
      items: { type: 'string' },
    },
    errors: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          word: { type: 'string' },
          fix: { type: 'string' },
        },
        required: ['word'],
      },
    },
    details: {
      type: 'object',
      properties: {
        grammar: { type: 'number' },
      },
      required: ['grammar'],
    },
  },
  required: ['score', 'level', 'errors'],
}

describe('schemaToFields and fieldsToSchema', () => {
  it('read a schema as fields and write it back the same', () => {
    const fields = schemaToFields(GRADE)!

    expect(fields.map(f => [f.depth, f.name, f.type, f.optional])).toEqual([
      [0, 'score', 'integer', false],
      [0, 'level', 'enum', false],
      [0, 'reasons', 'array', true],
      [0, 'errors', 'array', false],
      [1, 'word', 'string', false],
      [1, 'fix', 'string', true],
      [0, 'details', 'object', true],
      [1, 'grammar', 'number', false],
    ])
    expect(fieldsToSchema(fields)).toEqual(GRADE)
  })

  it('read a strict schema back as the plain one: a field that takes null is optional', () => {
    const strict = {
      type: 'object',
      properties: {
        score: { type: 'integer' },
        level: {
          type: ['string', 'null'],
          enum: ['A1', null],
        },
      },
      required: ['score', 'level'],
      additionalProperties: false,
    }

    expect(fieldsToSchema(schemaToFields(strict)!)).toEqual({
      type: 'object',
      properties: {
        score: { type: 'integer' },
        level: {
          type: 'string',
          enum: ['A1'],
        },
      },
      required: ['score'],
    })
  })

  it.each([
    [
      {
        type: 'object',
        properties: {
          score: { type: 'integer', minimum: 0 },
        },
      },
    ],
    [
      {
        type: 'object',
        properties: {
          any: {
            anyOf: [
              { type: 'string' },
            ],
          },
        },
      },
    ],
    [
      {
        type: 'object',
        additionalProperties: { type: 'string' },
      },
    ],
    [
      { type: 'array' },
    ],
  ])('leave to JSON what fields cannot show: %j', (schema) => {
    expect(schemaToFields(schema)).toBeNull()
  })

  it('leave out a field without a name, with its own fields', () => {
    const fields = [
      newSchemaField(0, { name: 'score', type: 'integer' }),
      newSchemaField(0, { type: 'object' }),
      newSchemaField(1, { name: 'lost' }),
    ]

    expect(fieldsToSchema(fields)).toEqual({
      type: 'object',
      properties: {
        score: { type: 'integer' },
      },
      required: ['score'],
    })
  })
})

describe('exampleToFields', () => {
  it('infers each field from an answer', () => {
    const fields = exampleToFields(JSON.stringify({
      score: 4,
      ratio: 0.5,
      ok: true,
      comment: null,
      tags: ['a'],
      errors: [
        { word: 'x' },
        { word: 'y', fix: 'z' },
      ],
      details: { grammar: 3 },
    }))

    expect(fields?.map(f => [
      f.depth,
      f.name,
      f.type,
      f.items,
      f.optional,
    ])).toEqual([
      [0, 'score', 'integer', 'string', false],
      [0, 'ratio', 'number', 'string', false],
      [0, 'ok', 'boolean', 'string', false],
      [0, 'comment', 'string', 'string', true],
      [0, 'tags', 'array', 'string', false],
      [0, 'errors', 'array', 'object', false],
      [1, 'word', 'string', 'string', false],
      [1, 'fix', 'string', 'string', false],
      [
        0,
        'details',
        'object',
        'string',
        false,
      ],
      [
        1,
        'grammar',
        'integer',
        'string',
        false,
      ],
    ])
  })

  it.each(['[1, 2]', 'not json', '"text"'])('wants a JSON object: %s', (text) => {
    expect(exampleToFields(text)).toBeNull()
  })
})

describe('schemaFieldErrors', () => {
  it('flags a name taken twice in the same object only', () => {
    const fields = [
      newSchemaField(0, { name: 'score' }),
      newSchemaField(0, { name: 'details', type: 'object' }),
      newSchemaField(1, { name: 'score' }),
      newSchemaField(0, { name: 'score' }),
    ]

    expect(schemaFieldErrors(fields).map(e => e.name)).toEqual([
      undefined,
      undefined,
      undefined,
      'Already a field here',
    ])
  })

  it('wants values for an enum and no dot in a name', () => {
    const errors = schemaFieldErrors([
      newSchemaField(0, { name: 'level', type: 'enum', values: ' , ' }),
      newSchemaField(0, { name: 'a.b' }),
      newSchemaField(0),
    ])

    expect(errors).toEqual([
      { values: 'List the values, separated by commas' },
      { name: 'A dot would split its path' },
      {},
    ])
  })
})

describe('fieldsEnd', () => {
  it('ends after the last of a field\'s own fields', () => {
    expect(fieldsEnd(schemaToFields(GRADE)!, 3)).toBe(6)
    expect(fieldsEnd(schemaToFields(GRADE)!, 0)).toBe(1)
  })
})

describe('outputSchemaIssue', () => {
  it.each([
    ['', 'Describe the answer: add a field'],
    ['{', 'Not valid JSON'],
    ['[]', 'The schema must be a JSON object'],
    ['{"type": "array"}', 'The schema must describe an object ("type": "object")'],
    ['{"type": "object", "properties": {}}', 'Describe the answer: add a field'],
    [
      JSON.stringify(GRADE),
      null,
    ],
  ])('%s', (text, issue) => {
    expect(outputSchemaIssue(text)).toBe(issue)
  })
})

describe('schemaPaths', () => {
  it('lists the values and the lists a mapping can read', () => {
    expect(schemaPaths(GRADE)).toEqual({
      paths: ['score', 'level', 'details.grammar'],
      list_paths: ['reasons', 'errors'],
    })
  })

  it('has none without a schema', () => {
    expect(schemaPaths(null)).toEqual({ paths: [], list_paths: [] })
  })
})
