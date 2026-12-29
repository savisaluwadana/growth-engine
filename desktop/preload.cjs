// The few things our own screens may ask the app to do. main.mjs checks who is asking.
const { contextBridge, ipcRenderer } = require('electron');
const ask = (name) => (...given) => ipcRenderer.invoke(name, ...given);

if (location.protocol === 'file:') {
  contextBridge.exposeInMainWorld('start', {
    state: ask('state'), start: ask('start'), stop: ask('stop'), keys: ask('keys'), enter: ask('enter'), folder: ask('folder'), linkNod: ask('link-nod'), nodKey: ask('nod-key'), visit: ask('visit'),
    onLine: (show) => { ipcRenderer.on('line', (_, line) => show(line)); },
  });
} else {
  contextBridge.exposeInMainWorld('growthApp', { open: ask('open'), close: ask('close'), setup: ask('setup') });
}
