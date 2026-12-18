import { useMemo, useState } from 'react'
import { t } from '../../i18n'
import { Btn, Dialog } from '../../ui'
import ProviderQualityMarks from '../settings/providerQualityMarks'
import { defaultSwitchOption, type SwitchModelOption } from './switchModelOptions'

export default function SwitchModelDialog({
  open,
  options,
  busy,
  onClose,
  onConfirm,
}: {
  open: boolean
  options: SwitchModelOption[]
  busy?: boolean
  onClose: () => void
  onConfirm: (choice: { connectionId: string; model: string }) => void
}) {
  const initial = useMemo(() => defaultSwitchOption(options), [options])
  const [selected, setSelected] = useState<string | null>(null)
  const keyOf = (o: SwitchModelOption) => `${o.connectionId}::${o.model}`
  const currentKey = selected ?? (initial ? keyOf(initial) : null)
  const current = options.find(o => keyOf(o) === currentKey) || initial

  return (
    <Dialog
      open={open}
      onClose={onClose}
      title={t('다른 모델로 다시 시도')}
      description={t('테스트된 연결을 선택해 계속하세요. 성공률이 가장 높은 항목이 기본 선택됩니다.')}
      footer={
        <div className="studio-actions">
          <Btn disabled={busy} onClick={onClose}>{t('취소')}</Btn>
          <Btn
            variant="cta"
            disabled={busy || !current}
            loading={busy}
            onClick={() => current && onConfirm({ connectionId: current.connectionId, model: current.model })}
          >
            {t('전환 후 다시 시도')}
          </Btn>
        </div>
      }
    >
      {!options.length ? (
        <p className="studio-muted">{t('다른 사용 가능한 연결이 없습니다. 먼저 설정에서 서비스 제공업체를 추가하고 테스트하세요.')}</p>
      ) : (
        <ul className="studio-switch-model-list" role="listbox" aria-label={t('사용 가능한 모델')}>
          {options.map(option => {
            const key = keyOf(option)
            const checked = key === currentKey
            return (
              <li key={key}>
                <button
                  type="button"
                  role="option"
                  aria-selected={checked}
                  className={`studio-switch-model-option${checked ? ' is-selected' : ''}`}
                  onClick={() => setSelected(key)}
                  disabled={busy}
                >
                  <span className="studio-switch-model-name">
                    <strong>{option.displayName}</strong>
                    <span className="studio-muted">{option.model}</span>
                  </span>
                  <ProviderQualityMarks preset={{ success_tier: option.success_tier }} />
                </button>
              </li>
            )
          })}
        </ul>
      )}
    </Dialog>
  )
}
