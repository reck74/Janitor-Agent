// afterSign hook of the Windows NSIS build (build.mjs packageNsis): Janitor.exe's CompanyName.
//
// Upstream stamps the exe identity on the pristine electron.exe in afterExtract
// (set-exe-identity.mjs, patched by P20-exe-identity to Janitor's EXE_IDENTITY). electron-builder 27
// then edits the version strings again when it "signs" the app (winPackager signAndEditResources,
// also with `win.sign: false`): ProductName/FileDescription from productName and LegalTrademarks
// from win.legalTrademarks agree with Janitor, but CompanyName comes from the package `author`
// (appInfo.companyName), which also names the installer's publisher. The author stays the owner's
// call, so this hook puts EXE_IDENTITY.CompanyName back on the exe afterwards, and nothing else.
//
// Same library electron-builder edits with (resedit, pure JS, a dependency of app-builder-lib), at
// the same point of the build (after its edit, before the targets): the ASAR integrity resource is
// left alone. Signing would have to run after this edit: the build refuses a signed Windows build.

import fs from 'node:fs'
import path from 'node:path'
import { createRequire } from 'node:module'
import { fileURLToPath, pathToFileURL } from 'node:url'

import { EXE_IDENTITY } from '../brand/platforms.mjs'

const APP_DIR = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..', '..', 'desktop')

/** resedit as app-builder-lib (the electron-builder apps/desktop packages with) resolves it. */
export async function loadResedit(appDir = APP_DIR) {
  const builder = fs.realpathSync(path.join(appDir, 'node_modules', 'electron-builder'))
  const lib = path.dirname(createRequire(path.join(builder, 'package.json')).resolve('app-builder-lib'))
  const entry = createRequire(path.join(lib, 'index.js')).resolve('resedit')

  return import(pathToFileURL(entry).href)
}

/** Set CompanyName in every language of the exe's version info; every other string is kept. */
export function setCompanyName(buffer, company, resedit) {
  const { NtExecutable, NtExecutableResource, Resource } = resedit
  const executable = NtExecutable.from(buffer)
  const res = NtExecutableResource.from(executable)
  const [info] = Resource.VersionInfo.fromEntries(res.entries)

  if (!info) throw new Error('the exe has no version information to correct')

  const languages = info.getAllLanguagesForStringValues()

  if (!languages.length) throw new Error('the exe version information has no string table')

  for (const lang of languages) info.setStringValues(lang, { CompanyName: company })
  info.outputToResourceEntries(res.entries)
  res.outputResource(executable)

  return Buffer.from(executable.generate())
}

export default async function afterSign(context) {
  if (context.electronPlatformName !== 'win32') return

  const options = context.packager.platformSpecificBuildOptions ?? {}

  if (options.sign !== false) {
    throw new Error('win-exe-company.mjs edits Janitor.exe after electron-builder signs it: a signed Windows build needs this edit moved before signing')
  }

  const exe = path.join(context.appOutDir, `${context.packager.appInfo.productFilename}.exe`)
  const resedit = await loadResedit()

  fs.writeFileSync(exe, setCompanyName(fs.readFileSync(exe), EXE_IDENTITY.CompanyName, resedit))
  console.log(`[janitor-desktop] ${path.basename(exe)}: CompanyName ${EXE_IDENTITY.CompanyName}`)
}
