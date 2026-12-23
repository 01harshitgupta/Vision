import { contextBridge, ipcRenderer } from 'electron'

export interface JarvisRuntimeConfig {
  backendUrl: string
  wsUrl: string
}

const api = {
  getConfig: (): Promise<JarvisRuntimeConfig> => ipcRenderer.invoke('jarvis:get-config')
}

contextBridge.exposeInMainWorld('jarvis', api)
