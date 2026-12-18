// Renderer copy written straight into components (F10-49b, directive #17):
// JSX text, aria-label/title/placeholder attributes, the label/title/description
// fields of option lists, ⌘K rows, theme presets and default names, which a
// first launch showed in English or with «Hermes». Exact literals, merged into
// brand/literals.mjs LITERALS (P8). scripts/visible-text.test.mjs fails on any
// new one, naming file and line, unless brand/visible-exceptions.mjs gives a
// reason. Spanish follows the catalogs' terms (chat, agente, Configuración).
//
// Each entry is [exact source text, replacement, expected count = 1]; the
// generated part keeps the quote each literal has in the source.

export const RENDERER_COPY = {
  "src/app/agent-settings/directory.tsx": [
    ["\"Your agents\"", "\"Tus agentes\""],
    ["\"All agents\"", "\"Todos los agentes\""],
    ["Shared by all your agents. Managed in Settings.", "Compartidas por todos tus agentes. Se gestionan en Configuración."],
    ["\n                  Open in Settings\n                ", "\n                  Abrir en Configuración\n                "]
  ],
  "src/app/agent-settings/settings-general.tsx": [
    ["\n                Remove photo\n              ", "\n                Quitar foto\n              "],
    ["\"Pick one of 256 cyanotype artworks and mask mode for this agent.\"", "\"Elige una de las 256 ilustraciones en cianotipia y el modo de máscara de este agente.\""],
    ["\"Artwork\"", "\"Ilustración\""]
  ],
  "src/app/capabilities/scope-selector.tsx": [
    ["'Hermes (default)'", "'Janitor (predeterminado)'"]
  ],
  "src/app/chat/composer/voice-activity.tsx": [
    ["\n        Stop\n      ", "\n        Detener\n      "]
  ],
  "src/app/chat/hooks/use-composer-actions.ts": [
    ["'Add files as context'", "'Añadir archivos como contexto'"],
    ["'Add folders as context'", "'Añadir carpetas como contexto'"]
  ],
  "src/app/chat/pr-tag.tsx": [
    ["`Open pull request #${pr.number}`", "`Abrir la pull request #${pr.number}`"]
  ],
  "src/app/chat/right-rail/preview-browser-bar.tsx": [
    ["\"More actions\"", "\"Más acciones\""],
    ["Developer", "Desarrollo", 2]
  ],
  "src/app/chat/route-tile.tsx": [
    ["'Agents'", "'Agentes'"],
    ["'Settings'", "'Configuración'"],
    ["\n      no page at ", "\n      no hay ninguna página en "]
  ],
  "src/app/chat/sidebar/portal/portal-bot-agent-items.tsx": [
    ["Open in new tab", "Abrir en una pestaña nueva"],
    ["Open recent session", "Abrir el chat reciente"]
  ],
  "src/app/chat/sidebar/session-actions-menu.tsx": [
    ["'Undo'", "'Deshacer'", 2],
    ["Remove from project", "Quitar del proyecto"],
    ["New project…", "Nuevo proyecto…"]
  ],
  "src/app/chat/sidebar/simplified-global-nav.tsx": [
    ["'Expand sidebar'", "'Expandir la barra lateral'", 2],
    ["'Collapse sidebar'", "'Contraer la barra lateral'"],
    ["\n            Release to collapse\n          ", "\n            Suelta para contraer\n          "],
    ["'Resize or collapse sidebar'", "'Cambiar el tamaño o contraer la barra lateral'"]
  ],
  "src/app/chat/sidebar/split-submenu.tsx": [
    ["'Right'", "'Derecha'"],
    ["'Down'", "'Abajo'"],
    ["'Left'", "'Izquierda'"]
  ],
  "src/app/command-center/index.tsx": [
    ["`${entry.day} · in ${compactNumber(entry.input_tokens)} · out ${compactNumber(entry.output_tokens)}`", "`${entry.day} · entrada ${compactNumber(entry.input_tokens)} · salida ${compactNumber(entry.output_tokens)}`"]
  ],
  "src/app/contrib/controller.tsx": [
    ["'Overview'", "'Resumen'", 3],
    ["'Toggle layout edit mode'", "'Activar o desactivar la edición del diseño'", 2],
    ["'Reload desktop plugins'", "'Recargar los plugins de la app'"],
    ["'Reset layout'", "'Restablecer el diseño'"],
    ["'Toggle status bar'", "'Mostrar u ocultar la barra de estado'"],
    ["'Toggle profile rail'", "'Mostrar u ocultar la barra de perfiles'"],
    ["'Toggle tabs'", "'Mostrar u ocultar las pestañas'"],
    ["'Keyboard shortcuts'", "'Atajos de teclado'"],
    ["'Export profile…'", "'Exportar perfil…'"],
    ["'Import profile…'", "'Importar perfil…'"],
    ["'Toggle logs'", "'Mostrar u ocultar los registros'"],
    ["'Toggle yolo'", "'Activar o desactivar YOLO'"]
  ],
  "src/app/contrib/layout-presets.ts": [
    ["'Sidebar left'", "'Barra lateral a la izquierda'"],
    ["'Sidebar right'", "'Barra lateral a la derecha'"],
    ["'Default'", "'Predeterminado'"]
  ],
  "src/app/contrib/panes.tsx": [
    ["log unavailable: ", "registro no disponible: "]
  ],
  "src/app/discovery/make-it-yours.tsx": [
    ["\"Scroll backgrounds left\"", "\"Desplazar los fondos a la izquierda\""],
    ["\"Scroll backgrounds right\"", "\"Desplazar los fondos a la derecha\""]
  ],
  "src/app/library/library-collections.tsx": [
    ["'Copy URL'", "'Copiar URL'", 2]
  ],
  "src/app/library/library-markdown-view.tsx": [
    ["\n                Retry\n              ", "\n                Reintentar\n              "],
    ["\n                Open file\n              ", "\n                Abrir archivo\n              "],
    ["\n            Open file\n          ", "\n            Abrir archivo\n          "]
  ],
  "src/app/pet-generate/components/generate-unavailable.tsx": [
    ["\n          Add an image backend to generate\n        ", "\n          Añade un backend de imágenes para generar\n        "],
    ["\n        Set up image generation\n      ", "\n        Configurar la generación de imágenes\n      "],
    ["Grab a key from", "Consigue una clave en"]
  ],
  "src/app/pet-generate/components/reference-chip.tsx": [
    ["\"Remove reference\"", "\"Quitar referencia\""]
  ],
  "src/app/pet-generate/pet-generate-content.tsx": [
    ["\n                  Add a reference\n                ", "\n                  Añadir una referencia\n                "]
  ],
  "src/app/pet-overlay/pet-overlay-app.tsx": [
    ["\"Message…\"", "\"Mensaje…\""],
    ["\"Open in Hermes\"", "\"Abrir en Janitor\""]
  ],
  "src/app/quick-entry/quick-entry-app.tsx": [
    ["'Not connected — open Hermes to reconnect'", "'Sin conexión: abre Janitor para reconectar'"],
    ["\n            Send to\n          ", "\n            Enviar a\n          "],
    ["\"Target session\"", "\"Chat de destino\""],
    ["\n              New session\n            ", "\n              Nuevo chat\n            "],
    ["'Ask Hermes…'", "'Pregunta a Janitor…'"]
  ],
  "src/app/redesign/overview-pane.tsx": [
    ["'Enable'", "'Activar'"],
    ["'Disable'", "'Desactivar'"],
    ["\"Overview\"", "\"Resumen\""],
    ["Needs you", "Te necesita"],
    ["Files from this chat show up here", "Aquí aparecen los archivos de este chat"]
  ],
  "src/app/redesign/portal-tab-overflow.tsx": [
    ["`${hiddenCount} more tabs`", "`${hiddenCount} pestañas más`"],
    ["`Search ${tabs.length} tabs`", "`Buscar en ${tabs.length} pestañas`", 2],
    ["`Close ${entry.label}`", "`Cerrar ${entry.label}`"],
    ["\n              Close all\n            ", "\n              Cerrar todo\n            "],
    ["\"Open in this panel\"", "\"Abrir en este panel\"", 3],
    ["Open in this panel", "Abrir en este panel"],
    ["\"More panel actions\"", "\"Más acciones del panel\"", 2],
    ["Close tool tabs", "Cerrar las pestañas de herramientas"]
  ],
  "src/app/right-sidebar/terminal/reveal-focus.ts": [
    ["'Toggle terminal'", "'Mostrar u ocultar la terminal'"]
  ],
  "src/app/settings/appearance-settings.tsx": [
    ["\n      From the VS Code Marketplace\n    ", "\n      Del Marketplace de VS Code\n    "],
    ["\n                  No installed themes match \"", "\n                  Ningún tema instalado coincide con «"]
  ],
  "src/app/settings/constants.ts": [
    ["'Hosted Hermes & Nous-trained models'", "'Modelos alojados en Nous Portal'"],
    ["'OpenAI-compatible direct model API'", "'API de modelos directa compatible con OpenAI'"],
    ["'Aggregator for hundreds of frontier models'", "'Agregador de cientos de modelos punteros'"],
    ["'Grok models (use OAuth for SuperGrok / Premium+)'", "'Modelos Grok (usa OAuth para SuperGrok / Premium+)'"],
    ["'Alibaba Cloud DashScope — Qwen and multi-vendor models'", "'Alibaba Cloud DashScope: Qwen y modelos de varios fabricantes'"],
    ["'Zhipu GLM-4.6 and Z.AI hosted endpoints'", "'Zhipu GLM-4.6 y endpoints alojados de Z.AI'"],
    ["'MiniMax-M2 and Hailuo international endpoints'", "'MiniMax-M2 y endpoints internacionales de Hailuo'"],
    ["'Inference Providers — 20+ open models via router.huggingface.co'", "'Inference Providers: más de 20 modelos abiertos vía router.huggingface.co'"],
    ["'Pay-as-you-go access to curated coding models'", "'Acceso de pago por uso a modelos de código seleccionados'"],
    ["'$10/month subscription for open coding models'", "'Suscripción de 10 $/mes a modelos de código abiertos'"],
    ["'build.nvidia.com or your own local NIM endpoint'", "'build.nvidia.com o tu propio endpoint NIM local'"],
    ["'Cloud-hosted open models from ollama.com'", "'Modelos abiertos alojados en la nube de ollama.com'"],
    ["'StepFun Step Plan coding models'", "'Modelos de código del Step Plan de StepFun'"],
    ["'MiMo-V2.5 and Xiaomi proprietary models'", "'MiMo-V2.5 y modelos propios de Xiaomi'"],
    ["'Arcee-hosted small + medium models'", "'Modelos pequeños y medianos alojados por Arcee'"],
    ["'GMI Cloud GPU + model serving'", "'GPU y servicio de modelos de GMI Cloud'"],
    ["'Azure AI Foundry custom endpoints (OpenAI / Anthropic-compatible)'", "'Endpoints propios de Azure AI Foundry (compatibles con OpenAI / Anthropic)'"],
    ["'Authenticate via AWS profile + region'", "'Autenticación con perfil y región de AWS'"],
    ["'Model'", "'Modelo'"],
    ["'Memory & Context'", "'Memoria y contexto'"],
    ["'Voice'", "'Voz'"],
    ["'Light'", "'Claro'"],
    ["'Dark'", "'Oscuro'"]
  ],
  "src/app/settings/fallback-models-field.tsx": [
    ["`Move fallback ${index + 1} up`", "`Subir el respaldo ${index + 1}`"],
    ["`Move fallback ${index + 1} down`", "`Bajar el respaldo ${index + 1}`"]
  ],
  "src/app/settings/memory/connect.tsx": [
    ["\n            Waiting for browser consent…\n          ", "\n            Esperando el consentimiento en el navegador…\n          "],
    ["\n            Cancel\n          ", "\n            Cancelar\n          "]
  ],
  "src/app/settings/memory/field-control.tsx": [
    ["'Leave blank to keep current value'", "'Déjalo vacío para conservar el valor actual'"]
  ],
  "src/app/settings/memory/provider-config-modal.tsx": [
    [" option for the", " del"],
    [". Blank fields fall back to the resolved host or\n            built-in default.\n          ", ". Los campos vacíos usan el host resuelto o\n            el valor predeterminado integrado.\n          "],
    [" configuration reference\n              ", " referencia de configuración\n              "],
    ["\n              Cancel\n            ", "\n              Cancelar\n            "],
    ["\n            Save changes\n          ", "\n            Guardar cambios\n          "]
  ],
  "src/app/settings/memory/provider-config-panel.tsx": [
    ["\n            Memory provider settings failed to load: ", "\n            No se pudieron cargar los ajustes del proveedor de memoria: "],
    ["\n            Retry\n          ", "\n            Reintentar\n          "],
    ["\"Loading memory provider settings...\"", "\"Cargando los ajustes del proveedor de memoria…\""]
  ],
  "src/app/settings/model-settings-unified.tsx": [
    ["'None'", "'Ninguno'"],
    ["`Paste ${selectedProviderRow?.key_env ?? 'API key'}`", "`Pega ${selectedProviderRow?.key_env ?? 'la clave API'}`"]
  ],
  "src/app/settings/model-settings.tsx": [
    ["'How hard the main model thinks before responding.'", "'Cuánto piensa el modelo principal antes de responder.'"]
  ],
  "src/app/settings/profile-scope.tsx": [
    ["No matching agents", "Ningún agente coincide"],
    ["`Search ${overflow.length} agents…`", "`Buscar entre ${overflow.length} agentes…`"],
    ["`Search ${profiles.length} agents…`", "`Buscar entre ${profiles.length} agentes…`"]
  ],
  "src/app/settings/providers-settings.tsx": [
    ["`${copy.disconnect} ${title} in terminal`", "`${copy.disconnect} ${title} en la terminal`"]
  ],
  "src/app/shell/window-controls.tsx": [
    ["\"Window controls\"", "\"Controles de ventana\""],
    ["\"Minimize window\"", "\"Minimizar la ventana\""],
    ["'Restore window'", "'Restaurar la ventana'"],
    ["'Maximize window'", "'Maximizar la ventana'"],
    ["\"Close window\"", "\"Cerrar la ventana\""]
  ],
  "src/app/starmap/node-context-menu.tsx": [
    ["\n              Edit ", "\n              Editar "],
    [">Edit {editing?.label}<", ">Editar {editing?.label}<"],
    ["'Archive skill' : 'Delete memory'", "'Archivar skill' : 'Eliminar recuerdo'"],
    // The noun in «Edit {noun}…»; `skill` stays (it is the Spanish term too, and the code compares it).
    ["const noun = target?.kind === 'memory' ? 'memory' : 'skill'", "const noun = target?.kind === 'memory' ? 'recuerdo' : 'skill'"],
    ["\n              Cancel\n            ", "\n              Cancelar\n            "],
    ["\"Delete\"", "\"Eliminar\""],
    ["\"This memory is removed permanently.\"", "\"Este recuerdo se elimina para siempre.\""],
    ["`Delete ${deleting?.label ?? ''}?`", "`¿Eliminar ${deleting?.label ?? ''}?`"]
  ],
  "src/app/starmap/timeline.tsx": [
    ["'Pause'", "'Pausar'"]
  ],
  "src/components/assistant-ui/embeds/alert.tsx": [
    ["'Warning'", "'Aviso'"]
  ],
  "src/components/assistant-ui/embeds/embed-consent.tsx": [
    ["`Always allow ${descriptor.label}`", "`Permitir siempre ${descriptor.label}`"]
  ],
  "src/components/assistant-ui/embeds/fail.tsx": [
    [">Failed to load {label} embed<", ">No se pudo cargar {label}<"]
  ],
  "src/components/assistant-ui/embeds/mermaid-embed.tsx": [
    ["\"Open diagram\"", "\"Abrir diagrama\""]
  ],
  "src/components/assistant-ui/embeds/scroll-gate.tsx": [
    ["\n        Hold ⌘ to zoom\n      ", "\n        Mantén ⌘ para hacer zoom\n      "]
  ],
  "src/components/assistant-ui/markdown-text.tsx": [
    ["\n          Open image\n        ", "\n          Abrir imagen\n        "],
    ["\n          Loading ", "\n          Cargando "]
  ],
  "src/components/assistant-ui/reference-kinds.ts": [
    ["'Files'", "'Archivos'"],
    ["'Folders'", "'Carpetas'"],
    ["'Sessions'", "'Chats'"],
    ["'Themes'", "'Temas'"]
  ],
  "src/components/assistant-ui/thread/agent-delivery.tsx": [
    [">Message from {target}<", ">Mensaje de {target}<"],
    ["\n              show message\n            ", "\n              mostrar mensaje\n            "]
  ],
  "src/components/assistant-ui/thread/assistant-message.tsx": [
    ["Replied to ", "Respuesta a "],
    ["\n        show reply\n      ", "\n        mostrar respuesta\n      "]
  ],
  "src/components/assistant-ui/thread/message-reactions.tsx": [
    ["\"Search…\"", "\"Buscar…\""],
    ["\n        Loading emoji…\n      ", "\n        Cargando emoji…\n      "],
    ["\n        No emoji found.\n      ", "\n        No se encontró ningún emoji.\n      "],
    ["\"More emoji\"", "\"Más emoji\""],
    ["`Remove ${reaction.emoji} reaction`", "`Quitar la reacción ${reaction.emoji}`"]
  ],
  "src/components/assistant-ui/thread/user-message.tsx": [
    [">Message from {sender}<", ">Mensaje de {sender}<"],
    ["\n            show message\n          ", "\n            mostrar mensaje\n          "]
  ],
  "src/components/assistant-ui/tool/fallback.tsx": [
    [">Search</span>", ">Buscar</span>"]
  ],
  "src/components/chat/media-attachment.tsx": [
    [" from the gateway (missing, unreadable, or too large).\n    ", " desde el gateway (no existe, no se puede leer o es demasiado grande).\n    "],
    ["\n        Open ", "\n        Abrir ", 2]
  ],
  "src/components/find-bar.tsx": [
    ["'Find in page'", "'Buscar en la página'", 2]
  ],
  "src/components/ui/agent-orb-picker.tsx": [
    ["\n            Invert\n          ", "\n            Invertir\n          "],
    ["\"Random artwork\"", "\"Ilustración al azar\""]
  ],
  "src/components/ui/pane-tab.tsx": [
    ["\"Scroll tabs left\"", "\"Desplazar las pestañas a la izquierda\""],
    ["\"Scroll tabs right\"", "\"Desplazar las pestañas a la derecha\""]
  ],
  "src/components/ui/split-button.tsx": [
    ["\"More actions\"", "\"Más acciones\""]
  ],
  "src/components/ui/zoomable.tsx": [
    ["\"Reset\"", "\"Restablecer\""],
    ["\"Zoom in\"", "\"Acercar\""],
    ["'Copy'", "'Copiar'"],
    ["\"Close\"", "\"Cerrar\""]
  ],
  "src/contrib/react/boundary.tsx": [
    ["`“${id}” failed to render`", "`«${id}» no se pudo mostrar`"],
    ["\n                Retry\n              ", "\n                Reintentar\n              "]
  ],
  "src/contrib/runtime-loader.ts": [
    ["`Shadowed by the bundled \"${plugin.id}\" plugin — this folder is no longer used and can be deleted.`", "`Lo sustituye el plugin incluido «${plugin.id}»: esta carpeta ya no se usa y se puede borrar.`"]
  ],
  "src/lib/commit-changelog.ts": [
    ["\"What's new\"", "\"Novedades\""],
    ["'In this update'", "'En esta actualización'"]
  ],
  "src/lib/desktop-slash-commands.ts": [
    ["'Start a new desktop chat'", "'Empieza un chat nuevo'"],
    ["'Stop the active turn and background processes'", "'Detiene el turno en curso y los procesos en segundo plano'"],
    ["'Branch the latest message into a new chat'", "'Ramifica el último mensaje en un chat nuevo'"],
    ["'Toggle YOLO — auto-approve dangerous commands'", "'Activa o desactiva YOLO: aprueba automáticamente las órdenes peligrosas'"],
    ["'Control the desktop wake-word listener [on|off|status]'", "'Controla la palabra de activación de la app [on|off|status]'"],
    ["'Hand off this session to a messaging platform'", "'Pasa este chat a una plataforma de mensajería'"],
    ["'Switch the active Hermes profile'", "'Cambia el agente activo'"],
    ["'Switch desktop theme or cycle to the next one'", "'Cambia el tema de la app o pasa al siguiente'"],
    ["'Rename the current session'", "'Cambia el nombre del chat actual'"],
    ["'Show desktop slash commands'", "'Muestra las órdenes de barra de la app'"],
    ["'Manage the agent browser [connect|disconnect|status]'", "'Gestiona el navegador del agente [connect|disconnect|status]'"],
    ["'Open the memory graph — skills + memories over time'", "'Abre el grafo de memoria: skills y recuerdos a lo largo del tiempo'"],
    ["'Switch the model for this session'", "'Cambia el modelo de este chat'"],
    ["'Resume a saved session'", "'Retoma un chat guardado'"],
    ["'Compress this conversation context'", "'Comprime el contexto de esta conversación'"],
    ["'Ask a side question about this conversation without interrupting it'", "'Haz una pregunta aparte sobre esta conversación sin interrumpirla'"],
    ["'Run a prompt in a background session'", "'Ejecuta una petición en un chat en segundo plano'"],
    ["'Back up N user turns and re-prompt (default 1)'", "'Retrocede N turnos tuyos y vuelve a preguntar (1 por defecto)'"],
    ["'Retry the last message (resend to agent)'", "'Reintenta el último mensaje (lo reenvía al agente)'"],
    ["'Inject a message after the next tool call without interrupting'", "'Inserta un mensaje tras la próxima llamada a herramienta sin interrumpir'"],
    ["'Queue a prompt for the next turn'", "'Pone en cola una petición para el siguiente turno'"],
    ["'Toggle or adopt a petdex mascot (/pet, /pet list, /pet boba)'", "'Activa o adopta una mascota de petdex (/pet, /pet list, /pet boba)'"],
    ["'Generate a new pet (opens the pet generator)'", "'Genera una mascota nueva (abre el generador)'"],
    ["'Show active subagents and background processes'", "'Muestra los subagentes activos y los procesos en segundo plano'"],
    ["'Show current configuration'", "'Muestra la configuración actual'"],
    ["'Show conversation history'", "'Muestra el historial de la conversación'"],
    ["'Save the transcript to a file [json|md|html] [filename] [redact]'", "'Guarda la transcripción en un archivo [json|md|html] [nombre] [redact]'"],
    ["'Export a profile to a shareable archive'", "'Exporta un perfil a un archivo para compartir'"],
    ["'Import a shared profile archive as a new profile'", "'Importa un archivo de perfil compartido como perfil nuevo'"],
    ["'Toggle message timestamps [on|off|status]'", "'Muestra u oculta la hora de los mensajes [on|off|status]'"],
    ["'Open the command palette'", "'Abre la paleta de órdenes'"],
    ["'Show current session status'", "'Muestra el estado del chat actual'"],
    ["'Review staged skill writes and approval mode'", "'Revisa las escrituras de skills pendientes y el modo de aprobación'"]
  ],
  "src/lib/portal-profile-color.ts": [
    ["'Blue'", "'Azul'"],
    ["'Pink'", "'Rosa'"],
    ["'Red'", "'Rojo'"],
    ["'Orange'", "'Naranja'"],
    ["'Yellow'", "'Amarillo'"],
    ["'Green'", "'Verde'"],
    ["'Cyan'", "'Cian'"]
  ],
  "src/lib/project-idea-templates.ts": [
    ["'Learn-by-building'", "'Aprender construyendo'"]
  ],
  "src/plugins/hermes-bots/bot-row.tsx": [
    ["\n          Open recent session\n        ", "\n          Abrir el chat reciente\n        "]
  ],
  "src/plugins/hermes-bots/canonical-group-overview.tsx": [
    ["Files from this chat show up here", "Aquí aparecen los archivos de este chat"],
    ["\"Overview\"", "\"Resumen\""],
    ["Needs you", "Te necesita"]
  ],
  "src/plugins/hermes-bots/data.ts": [
    ["'On demand'", "'Bajo demanda'"],
    ["'Unavailable'", "'No disponible'"],
    ["'Ready'", "'Listo'"],
    ["'Status unknown'", "'Estado desconocido'"]
  ],
  "src/plugins/hermes-bots/pet.tsx": [
    ["\n        No pets in the petdex gallery. Run `hermes pets` to explore.\n      ", "\n        No hay mascotas en la galería de petdex. Ejecuta `janitor pets` para explorarla.\n      "],
    ["`Search ${pets.length} pets…`", "`Buscar entre ${pets.length} mascotas…`"]
  ],
  "src/plugins/hermes-bots/plugin.tsx": [
    ["'New bot…'", "'Nuevo bot…'"],
    ["'This chat never resets'", "'Este chat nunca se reinicia'"]
  ],
  "src/plugins/hermes-bots/profile-ops.ts": [
    ["`${meta.title} (copy)`", "`${meta.title} (copia)`"]
  ],
  "src/plugins/hermes-bots/roster-actions.ts": [
    ["`\\uD83E\\uDD16 New message for ${label}`", "`\\uD83E\\uDD16 Nuevo mensaje para ${label}`"],
    ["`${label} has new activity`", "`${label} tiene actividad nueva`"]
  ],
  "src/plugins/hermes-bots/roster-pane-dialogs.tsx": [
    ["'This will permanently delete the bot '", "'Esto borra para siempre el bot '"],
    ["' and its associated Hermes profile at '", "' y su perfil de Janitor en '"],
    [". This cannot be undone.\n            ", ". No se puede deshacer.\n            "]
  ],
  "src/store/activity.ts": [
    ["'Session task'", "'Tarea del chat'"],
    ["'Agent task running'", "'Tarea del agente en curso'"]
  ],
  "src/store/onboarding.ts": [
    ["'Open Local models'", "'Abrir Modelos locales'"],
    ["'Choose another model'", "'Elegir otro modelo'"],
    ["'Local model unavailable'", "'Modelo local no disponible'"],
    ["'Hermes is ready'", "'Janitor está listo'"],
    ["'Tool Gateway enabled'", "'Tool Gateway activado'"],
    ["'Runtime not ready'", "'El entorno de ejecución no está listo'"]
  ],
  "src/store/pet-generate.ts": [
    ["'View'", "'Ver'"]
  ],
  "src/themes/context.tsx": [
    ["'Light'", "'claro'"],
    ["'Dark'", "'oscuro'"]
  ],
  "src/themes/portal.ts": [
    ["'Portal typography and the new Hermes desktop surfaces'", "'Tipografía Portal y las superficies nuevas de la app'"],
    ["'Hermes Portal'", "'Portal'"]
  ],
  "src/themes/presets.ts": [
    ["'GitHub Light Default and Dark Default'", "'GitHub claro y oscuro predeterminados'"],
    ["'GitHub chrome, Nous blue accent'", "'Marco de GitHub con acento azul índigo'"],
    ["'Soothing pastels — Latte and Mocha'", "'Pasteles suaves: Latte y Mocha'"],
    ["'Warm, low-contrast forest greens'", "'Verdes de bosque cálidos y de bajo contraste'"],
    ["'Fixed-contrast light and dark'", "'Claro y oscuro de contraste fijo'"],
    ["'Glass neutrals, cream on mission-blue'", "'Neutros de cristal, crema sobre azul misión'"],
    ["\"Gold on navy, the CLI's original look\"", "\"Oro sobre azul marino, el aspecto original de la terminal\""],
    ["'Deep blue-violet with cool accents'", "'Azul violeta profundo con acentos fríos'"],
    ["'Warm crimson and bronze — forge vibes'", "'Carmesí cálido y bronce: aire de forja'"],
    ["'Clean grayscale — minimal and focused'", "'Escala de grises limpia: mínima y centrada'"],
    ["'Pure black and graphite — a true neutral, zero tint'", "'Negro puro y grafito: neutro de verdad, sin tinte'"],
    ["'Neon green on black — matrix terminal'", "'Verde neón sobre negro: terminal tipo matrix'"],
    ["'Slate'", "'Pizarra'"],
    ["'Cool slate blue — focused developer theme'", "'Azul pizarra frío: tema centrado para desarrollo'"],
    ["'Nous'", "'Índigo'"],
    ["'Nous Alt'", "'Índigo cristal'"],
    ["'Classic Hermes'", "'Clásico'"]
  ],
  "src/themes/vscode.ts": [
    ["'Imported from VS Code'", "'Importado de VS Code'"]
  ],
  "src/app/capabilities/catalog/catalog-detail.tsx": [
    ["`Hermes ${", "`Janitor ${"]
  ],
  "src/lib/boot-failure.ts": [
    ["'Hermes couldn’t load'", "'Janitor no pudo cargarse'"]
  ],
  "src/lib/browser-notifications.ts": [
    ["'Hermes'", "'Janitor'"]
  ],
  "src/plugins/hermes-bots/canonical-chat.ts": [
    ["'Hermes'", "'Janitor'", 2]
  ],
  "src/plugins/hermes-bots/canonical-groups.ts": [
    ["'Hermes'", "'Janitor'"]
  ],
  "src/plugins/hermes-bots/group-chat.ts": [
    ["'Hermes'", "'Janitor'", 2]
  ],
  "src/plugins/hermes-bots/labels.ts": [
    ["'Hermes'", "'Janitor'"]
  ],
  "src/plugins/kanban/transfer.ts": [
    ["'Hermes board'", "'Tablero de Janitor'"]
  ],
  "src/store/browser-tab-title.ts": [
    ["'Hermes'", "'Janitor'"]
  ],
  "src/store/profile-share.ts": [
    ["'Hermes profile'", "'Perfil de Janitor'"]
  ],
  "src/store/profile.ts": [
    ["'Hermes'", "'Janitor'"]
  ],
  "src/themes/accents.ts": [
    ["'Nous blue'", "'Azul índigo'"]
  ],
  "src/themes/skin.ts": [
    ["'Hermes skin'", "'Skin de la terminal'"]
  ]
}

// Written by hand: ids shown as labels, and copy the scans cannot see.
export const RENDERER_COPY_BY_HAND = {
  // ⌘K toggle rows: the state note beside each verb.
  'src/app/command-palette/contrib.ts': [["    detail: () => (get() ? 'on' : 'off'),", "    detail: () => (get() ? 'activado' : 'desactivado'),"]],
  // Enum options without a catalog label were prettified ids (`balanced` → «Balanced»).
  'src/app/settings/config-field.tsx': [
    // Fields whose description only the backend schema has (English).
    [
      '    schema.description ??\n',
      "    // Janitor build (F10-49b): backend schema descriptions with no catalog entry, in Spanish.\n    ({ 'memory.provider': 'Plugin que aporta la memoria externa del agente' } as Record<string, string>)[schemaKey] ??\n    schema.description ??\n"
    ],
    [
      '  const label = (option: string) =>\n' +
        '    option\n' +
        '      ? (optionLabels?.[option] ?? (BUILTIN_CHOICE[schemaKey] === option ? c.builtinEngine : prettyName(option)))\n',
      '  // Janitor build (F10-49b): option ids the settings show as words, in Spanish.\n' +
        '  const janitorWords: Record<string, string> = {\n' +
        "    manual: 'Manual', smart: 'Inteligente', off: 'Desactivado', on: 'Activado', native: 'Nativo', text: 'Texto',\n" +
        "    project: 'Proyecto', strict: 'Estricto', small: 'Pequeño', medium: 'Mediano', tiny: 'Mínimo', none: 'Ninguno',\n" +
        "    minimal: 'Mínimo', low: 'Bajo', high: 'Alto', verbatim: 'Literal', stash: 'Apartar', discard: 'Descartar',\n" +
        "    patient: 'Paciente', balanced: 'Equilibrado', snappy: 'Rápido', always: 'Siempre', never: 'Nunca', ask: 'Preguntar'\n" +
        '  }\n' +
        '  const label = (option: string) =>\n' +
        '    option\n' +
        '      ? (optionLabels?.[option] ?? (BUILTIN_CHOICE[schemaKey] === option ? c.builtinEngine : (janitorWords[option] ?? prettyName(option))))\n'
    ]
  ],
  // Completion sound names (Settings ▸ Notificaciones).
  'src/lib/completion-sound.ts': [
    ["name: 'None',", "name: 'Ninguno',"],
    ["name: 'Two-note comfort',", "name: 'Dos notas suaves',"],
    ["name: 'Glass ping',", "name: 'Ping de cristal',"],
    ["name: 'Soft marimba',", "name: 'Marimba suave',"],
    ["name: 'Tri-tone message',", "name: 'Mensaje de tres tonos',"],
    ["name: 'Airy whoosh',", "name: 'Soplo de aire',"],
    ["name: 'Discovery cluster',", "name: 'Racimo de descubrimiento',"],
    ["name: 'Systems online',", "name: 'Sistemas en línea',"],
    ["name: 'IBM terminal',", "name: 'Terminal IBM',"],
    ["name: 'Modem chirp',", "name: 'Pitido de módem',"],
    ["name: 'Wind chimes',", "name: 'Carillón de viento',"],
    ["name: 'Singing bowl',", "name: 'Cuenco tibetano',"],
    ["name: 'Harp lift',", "name: 'Arpa ascendente',"],
    ["name: 'Sonar ping',", "name: 'Ping de sonar',"],
    ["name: 'Music box',", "name: 'Caja de música',"]
  ],
  // Spanish catalog sentences about features the build hides (hosted connectors, the
  // Nous credits route of GPT-Live): the rest of each sentence stays.
  'src/i18n/es.ts': [
    // en.ts takes its settings field copy from '@/app/settings/constants'; the catalog
    // linker now follows `@/` imports, which surfaced these two labels es lacks. es keeps
    // flat dotted keys in fieldLabels (defineFieldCopy), so they go in beside their siblings.
    [
      "      'stt.deepinfra.model': 'Modelo STT de DeepInfra',\n",
      "      'stt.deepinfra.model': 'Modelo STT de DeepInfra',\n      'stt.gemini.model': 'Modelo de voz a texto de Gemini',\n      'stt.gemini.mode': 'Modo de transcripción de Gemini',\n"
    ],
    [" Las cuentas de conectores alojados se comparten entre los agentes que usan la misma cuenta de Nous.'", "'"],
    ["; las cuentas de conectores alojados se comparten entre los agentes que usan la misma cuenta de Nous.'", ".'"],
    [
      " En Auto, gpt-live usa primero la sesión, luego la clave y por último tus créditos de Nous (cuenta de Nous con acceso de pago, se cobra por segundo), también cuando las otras no pueden atender la llamada.'",
      " En Auto, gpt-live usa primero la sesión y luego la clave.'"
    ]
  ],
  'src/app/capabilities/ui/agent-capability-copy.ts': [
    ['bannerBody: count => `${count} plugins de Nous y la comunidad.`,', 'bannerBody: count => `${count} plugins oficiales y de la comunidad.`,']
  ],
  // The tab title of a chat without one.
  'src/lib/chat-runtime.ts': [["export const NEW_SESSION_TITLE = 'New session'", "export const NEW_SESSION_TITLE = 'Nuevo chat'"]],
  // Ids shown as chips (source tier, kind, category): `bundled` read «Bundled».
  'src/app/capabilities/catalog/catalog-data.ts': [
    [
      'export const catalogLabel = (value: string) =>\n' +
        "  value.includes('.') ? value : value.replace(/[-_]+/g, ' ').replace(/\\b\\w/g, c => c.toUpperCase())",
      '// Janitor build (F10-49b): ids the app shows as words, in Spanish.\n' +
        'const JANITOR_CATALOG_WORDS: Record<string, string> = {\n' +
        "  bundled: 'Incluido', entrypoint: 'Paquete instalado', official: 'Oficial', verified: 'Verificado',\n" +
        "  community: 'Comunidad', user: 'Tuyo', local: 'Local', hub: 'Hub', 'built-in': 'Integrado', desktop: 'App',\n" +
        "  general: 'General', disk: 'Disco', security: 'Seguridad', productivity: 'Productividad',\n" +
        "  research: 'Investigación', 'software-development': 'Desarrollo de software', 'web-development': 'Desarrollo web',\n" +
        "  creative: 'Creatividad', media: 'Multimedia', email: 'Correo', 'note-taking': 'Notas',\n" +
        "  'social-media': 'Redes sociales', web: 'Web', 'autonomous-ai-agents': 'Agentes autónomos',\n" +
        "  'data-science': 'Ciencia de datos', finance: 'Finanzas', gaming: 'Juegos', health: 'Salud',\n" +
        "  payments: 'Pagos', 'smart-home': 'Hogar inteligente', communication: 'Comunicación', setting: 'Ajustes'\n" +
        '}\n' +
        'export const catalogLabel = (value: string) =>\n' +
        '  JANITOR_CATALOG_WORDS[value.toLowerCase()] ??\n' +
        "  (value.includes('.') ? value : value.replace(/[-_]+/g, ' ').replace(/\\b\\w/g, c => c.toUpperCase()))"
    ]
  ],
  // An installed agent plugin's source pill printed the raw id (`bundled`, `entrypoint`).
  'src/app/capabilities/plugins/plugins-tab.tsx': [
    ['    return <Pill>{pkg.agent.source}</Pill>\n', '    return <Pill>{catalogLabel(pkg.agent.source)}</Pill>\n'],
    ["import { type CatalogEntry, parseCatalog } from '../catalog/catalog-data'", "import { type CatalogEntry, catalogLabel, parseCatalog } from '../catalog/catalog-data'"]
  ],
  // Settings ▸ Modelos ▸ Mezcla de agentes: the preset upstream names `default`.
  'src/app/settings/model-settings-unified.tsx': [
    ['  return activeName\n}\n\nexport function MoreModelSettingsSection', "  return activeName === 'default' ? 'Predeterminado' : activeName\n}\n\nexport function MoreModelSettingsSection"]
  ],
  // `/skin` replies.
  'src/themes/use-skin-command.ts': [
    ["return 'No desktop themes are available.'", "return 'No hay temas disponibles.'"],
    ['return `Desktop theme switched to ${next.label}.`', 'return `Tema cambiado a ${next.label}.`'],
    ["return ['Desktop themes:', ...rows, '', 'Use /skin <name>, or /skin to cycle.'].join('\\n')", "return ['Temas:', ...rows, '', 'Usa /skin <nombre>, o /skin para pasar al siguiente.'].join('\\n')"],
    ["return `Unknown desktop theme: ${arg}\\nAvailable: ${availableThemes.map(t => t.name).join(', ')}`", "return `Tema desconocido: ${arg}\\nDisponibles: ${availableThemes.map(t => t.name).join(', ')}`"],
    ['return `Desktop theme switched to ${target.label}.`', 'return `Tema cambiado a ${target.label}.`']
  ],
  // Words the English detector does not know, in the same option lists.
  'src/app/contrib/layout-presets.ts': [
    ["title: 'Basic',", "title: 'Básico',"],
    ["title: 'Focus',", "title: 'Enfoque',"]
  ],
  'src/app/agent-settings/directory.tsx': [['>AI accounts &amp; keys<', '>Cuentas y claves de IA<']],
  // Live voice copy without the Nous route (P18-no-nous-voice-route hides it).
  'src/app/settings/voice-kinds-copy.ts': [
    [
      "'Aún no hay ninguna voz en vivo configurada. Para llamadas en vivo, inicia sesión en una cuenta de Nous con acceso de pago (GPT-Live la usa), o prepara uno de los motores de abajo.'",
      "'Aún no hay ninguna voz en vivo configurada. Para llamadas en vivo, prepara uno de los motores de abajo.'"
    ],
    [
      "'La voz en vivo necesita una cuenta de Nous con acceso de pago, iniciar sesión con ChatGPT o una clave de OpenAI, xAI o Gemini'",
      "'La voz en vivo necesita iniciar sesión con ChatGPT o una clave de OpenAI, xAI o Gemini'"
    ],
    ["readyNous: 'Listo: sesión iniciada en Nous',", "readyNous: 'Listo',"],
    [
      'needsNousOrSignInOrKey: (account, vendor) => `Necesita iniciar sesión en Nous, iniciar sesión con ${account} o una clave API de ${vendor}`,',
      'needsNousOrSignInOrKey: (account, vendor) => `Necesita iniciar sesión con ${account} o una clave API de ${vendor}`,'
    ]
  ]
}
