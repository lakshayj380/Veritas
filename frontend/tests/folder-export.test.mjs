import { test } from 'node:test';
import assert from 'node:assert/strict';
import { zipSync, unzipSync, strToU8, strFromU8 } from 'fflate';
import { outputPath } from '../src/lib/folder-path.ts';

test('preserves folders and uses the protected export name in ZIP output', () => {
  const path = outputPath('records/ward-a/patient.pdf', 'medshield-123-public.pdf').join('/');
  const archive = zipSync({ [path]: strToU8('protected') });
  assert.equal(strFromU8(unzipSync(archive)[path]), 'protected');
  assert.equal(path, 'records/ward-a/medshield-123-public.pdf');
});

test('rejects unsafe folder paths and export filenames', () => {
  for (const path of ['/absolute/file', 'records/../file', 'records/./file', 'records\\file', 'records//file']) {
    assert.throws(() => outputPath(path, 'protected.pdf'));
  }
  for (const name of ['../file', 'folder/file', 'file\\name', '']) {
    assert.throws(() => outputPath('records/file', name));
  }
});
