import { ModelsResponse } from '../api'

// 探测成功的 provider 列表（失败的 provider 不出现在选项里）
export function okProviders(models: ModelsResponse | null): [string, string[]][] {
  if (!models) return []
  return Object.entries(models.providers)
    .filter(([, p]) => p.ok && p.models.length > 0)
    .map(([name, p]) => [name, p.models])
}

// 模型下拉的 <optgroup> 选项（首项"默认（配置）"由调用方加）；值为 "provider/model"
export function modelOptGroups(models: ModelsResponse | null) {
  return okProviders(models).map(([name, ms]) => (
    <optgroup key={name} label={name}>
      {ms.map((m) => (
        <option key={`${name}/${m}`} value={`${name}/${m}`}>{name} / {m}</option>
      ))}
    </optgroup>
  ))
}
