import { h, render } from 'vue'
import TableColumnOrderDialog from '../components/common/TableColumnOrderDialog.vue'
import { createResizableColumns } from './resizableColumns.js'
import { createTableColumnLayout } from '../utils/tableColumnLayout.js'

const instances = new WeakMap()

// Opt in only when the key covers row identities/order, column structure and spans.
// Plain cell edits can then leave the reordered DOM and resize handles in place.
function canReuseLayout({ value, oldValue }) {
  if (value?.structureKey == null || !oldValue) return false
  return value === oldValue || (Object.keys(value).length === Object.keys(oldValue).length &&
    Object.keys(value).every(key => value[key] === oldValue[key]))
}

export const openTableColumnSettings = table => instances.get(table)?.open()
export const closeTableColumnSettings = table => instances.get(table)?.close()

function createTableLayout(table, binding) {
  let value = binding.value
  let host = null
  let dialog = null
  let dialogVisible = false
  let restoreDialogFocus = true
  const appContext = binding.instance?.$?.appContext
  const resize = createResizableColumns(table, false)

  const renderDialog = () => {
    const vnode = h(TableColumnOrderDialog, {
      visible: dialogVisible,
      columns: dialog.columns,
      defaultColumns: dialog.defaultColumns,
      hiddenKeys: dialog.hiddenKeys,
      focusOnOpen: value?.focusOnOpen !== false,
      restoreFocusOnClose: restoreDialogFocus,
      'onUpdate:visible': visible => {
        dialogVisible = visible
        restoreDialogFocus = true
        renderDialog()
      },
      onApply: (keys, hiddenKeys) => {
        dialog.apply(keys, hiddenKeys)
        dialogVisible = false
        restoreDialogFocus = true
        renderDialog()
      }
    })
    vnode.appContext = appContext
    render(vnode, host)
  }

  const prepareUpdate = () => {
    resize.suspend()
    order.restore()
  }

  const sync = nextValue => {
    value = nextValue
    order.sync(value)
    resize.sync(value)
  }

  const order = createTableColumnLayout(table, {
    openDialog: next => {
      dialog = next
      dialogVisible = true
      restoreDialogFocus = true
      if (!host) {
        host = table.ownerDocument.createElement('div')
        host.className = 'table-layout-dialog-host'
        table.ownerDocument.body.appendChild(host)
      }
      renderDialog()
    },
    onChange: ({ keys, hiddenKeys }) => {
      prepareUpdate()
      sync(value)
      value?.onReorder?.({ keys, hiddenKeys })
    }
  })

  sync(value)
  return {
    open: order.open,
    close() {
      if (!dialogVisible) return
      dialogVisible = false
      restoreDialogFocus = false
      renderDialog()
    },
    prepareUpdate,
    sync(nextValue) {
      this.close()
      sync(nextValue)
    },
    destroy() {
      resize.destroy()
      order.destroy()
      if (host) {
        render(null, host)
        host.remove()
      }
    }
  }
}

export default {
  mounted(table, binding) {
    instances.set(table, createTableLayout(table, binding))
  },
  beforeUpdate(table, binding) {
    // Structural patches need the original child order, including v-for fragment anchors.
    if (!canReuseLayout(binding)) instances.get(table)?.prepareUpdate()
  },
  updated(table, binding) {
    if (!canReuseLayout(binding)) instances.get(table)?.sync(binding.value)
  },
  beforeUnmount(table) {
    instances.get(table)?.destroy()
    instances.delete(table)
  }
}
