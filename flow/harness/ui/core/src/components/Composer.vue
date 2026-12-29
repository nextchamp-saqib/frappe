<template>
	<div
		ref="dock"
		class="pointer-events-none absolute inset-x-0 bottom-0 z-10 max-md:bg-surface-base"
		:class="[rounded ? 'px-3 pb-2.5' : 'px-5 pb-3.5', flow.options.promptRail !== false ? 'md:px-10' : '']"
		:style="lift ? { bottom: `${lift}px` } : null"
	>
		<!-- the box floats over the thread; a narrow frame's strip around it hides the thread under it -->
		<!-- as wide as the thread (chat.css), with the same room at the sides for its prompt rail -->
		<div ref="stack" class="flow-column pointer-events-auto relative mx-auto">
			<ModelPalette
				v-if="paletteView === 'models'"
				:providers="has('providers')"
				:query="subQuery"
				@close="closePalettes"
				@back="openCommands"
				@providers="paletteView = 'providers'"
			/>
			<ThinkingPalette
				v-if="paletteView === 'thinking'"
				:query="subQuery"
				@close="closePalettes"
				@back="openCommands"
			/>
			<ProvidersDialog
				v-if="paletteView === 'providers'"
				:query="subQuery"
				@close="closePalettes"
				@back="openCommands"
			/>
			<!-- a host's own pages, opened by its commands or toolbar pickers -->
			<slot name="palette" :view="paletteView" :query="subQuery" :close="closePalettes" :back="openCommands" />

			<!-- a host's one line over the box, such as why nothing can be sent now -->
			<slot name="note" />

			<!-- slash-command palette -->
			<PalettePanel v-if="menuOpen" :title="__('Commands')" :query="slash?.query ?? ''" @close="closePalettes">
				<div class="flow-palette-list overflow-y-auto p-1">
					<template v-for="(m, i) in menuItems" :key="m.name">
						<!-- a heading takes a row's height, and a gap above it sets its section off; the
						     first sits in the list's top padding -->
						<div v-if="m.section" class="flex h-8 items-center px-[11px] text-base-medium text-ink-gray-5" :class="i ? 'mt-2' : '-mt-1'">
							{{ m.section }}
						</div>
						<button data-palette-item class="flow-palette-row" @click="pick(m)">
							<!-- skills go without: their section names them -->
							<span
								v-if="!m.skill"
								class="size-4 flex-none"
								:class="m.icon"
								aria-hidden="true"
							/>
							<span class="max-w-[40%] flex-none truncate">{{ m.label }}</span>
							<span class="flow-palette-hint min-w-0 flex-1 truncate">{{ m.hint }}</span>
							<!-- a command that opens another list says so -->
							<span
								v-if="m.stacked"
								class="lucide-chevron-right flow-palette-hint size-4 flex-none"
								aria-hidden="true"
							/>
						</button>
					</template>
					<div v-if="!menuItems.length" class="flow-palette-empty">
						{{ __("No matching commands") }}
					</div>
				</div>
			</PalettePanel>

			<!-- @-mention file picker -->
			<FileMentionPalette
				v-if="mentionActive"
				:query="mention.query"
				@pick="pickMention"
				@browse="replaceMention('@')"
				@close="mentionDismissed = true"
			/>

			<!-- the pending approval rides with the composer, wherever the thread is scrolled;
			     the batch answers one call at a time, so the next call takes the card over -->
			<ApprovalCard
				v-if="approval"
				ref="card"
				:key="approval.call.id"
				:call="approval.call"
				:position="approval.position"
				:total="approval.total"
				:subagent="approval.subagent"
				class="mb-2"
			/>

			<!-- the queue: messages waiting for the run to end, in the user's words, to change, take back or send now -->
			<!-- at its foot, a turn's Stop while the box's own button is something else -->
			<div
				v-if="queuedRows.length || stopLine"
				class="mx-3.5 -mb-1.5 flex flex-col divide-y divide-outline-gray-2 rounded-t-[10px] border border-b-0 border-outline-gray-2 bg-surface-gray-2 px-3 pb-2.5 pt-1"
			>
				<div v-for="item in queuedRows" :key="item.key" class="flex min-h-5 items-start gap-2 py-1">
					<span class="flex-none py-0.5 text-base-medium text-ink-gray-6">{{ item.steering ? __("Steering") : __("Queued") }}</span>
					<textarea
						v-if="editing === item.key && !item.steering"
						ref="queueEditor"
						v-model="editText"
						rows="2"
						class="min-w-0 flex-1 resize-none rounded-4 border-0 bg-surface-white px-1.5 py-0.5 text-base text-ink-gray-8 focus:ring-1 focus:ring-outline-gray-3"
						:aria-label="__('Change the queued message')"
						@keydown.enter.exact.prevent="saveQueued(item)"
						@keydown.esc.stop.prevent="editing = null"
						@focus="hadFocus = false"
						@blur="saveQueued(item, giveFocusBack)"
					/>
					<!-- one line: a press shows the rest of words that are cut, the next one changes a queued row's -->
					<button
						v-else
						class="min-w-0 flex-1 py-0.5 text-left text-base text-ink-gray-7"
						:class="[unfolded === item.key ? 'max-h-40 overflow-y-auto whitespace-pre-wrap break-words' : 'truncate', !item.steering && 'hover:text-ink-gray-9']"
						:title="item.label"
						@click="pressWords(item, $event)"
					>
						{{ item.label }}
					</button>
					<!-- a compaction takes no steering: the queue waits for it to end -->
					<button
						v-if="!item.steering && !compacting && !item.sendDisabled && editing !== item.key"
						class="flex h-6 flex-none items-center rounded-4 px-2 text-base-medium text-ink-gray-7 hover:bg-surface-gray-3 hover:text-ink-gray-9"
						:title="sendTitle"
						:disabled="disabled"
						@click="pressRow(item, steerQueued)"
					>
						{{ sendLabel }}
					</button>
					<button
						v-if="!item.steering && editing !== item.key && !item.pending"
						class="grid h-6 w-5 flex-none place-items-center rounded-4 text-ink-gray-5 hover:bg-surface-gray-3 hover:text-ink-gray-9"
						:title="__('Take it back')"
						:disabled="disabled"
						@click="pressRow(item, dropQueued)"
					>
						<span class="lucide-x size-3" aria-hidden="true" />
					</button>
				</div>
				<div v-if="stopLine" ref="stopRow" class="flex items-center justify-between gap-2" :class="layout.phone ? 'min-h-11' : 'min-h-5 py-1'">
					<span class="text-base-medium text-ink-gray-6">{{ __("Working") }}</span>
					<!-- the box keeps the focus, and with it a phone's keyboard -->
					<button
						data-stop-line
						class="flex flex-none items-center justify-center rounded-4 text-base-medium text-ink-gray-7 hover:bg-surface-gray-3 hover:text-ink-gray-9"
						:class="layout.phone ? 'h-11 min-w-11 px-3' : 'h-6 px-2'"
						:disabled="disabled"
						@mousedown.prevent
						@keydown.enter="ignoreHeld"
						@click="pressStopLine"
					>
						{{ __("Stop") }}
					</button>
				</div>
			</div>

			<!-- a fieldset: disabling it disables every control inside, a host's pickers included -->
			<fieldset
				:disabled="disabled"
				class="flow-composer-surface relative flex min-w-0 border border-outline-gray-2 focus-within:border-outline-gray-3 dark:border-transparent dark:focus-within:border-transparent"
				:class="rounded ? 'flow-round-box flex-wrap items-end gap-1 rounded-[24px] p-1' : oneLine ? 'rounded-6 items-center gap-1 px-2 py-1.5' : tall ? 'rounded-6 flex-col gap-4 p-2.5' : 'rounded-6 flex-col gap-2 p-2'"
			>
				<div
					v-if="fileDragging"
					class="pointer-events-none absolute inset-0 z-30 flex items-center justify-center gap-2 border border-dashed border-outline-gray-4 bg-surface-gray-1 text-base-medium text-ink-gray-7"
					:class="rounded ? 'rounded-[24px]' : 'rounded-6'"
				>
					<span class="lucide-paperclip size-4" aria-hidden="true" />
					{{ __("Drop files to attach") }}
				</div>
				<button
					v-if="needsCwd"
					class="flex w-full items-center gap-2.5 rounded-6 border border-dashed border-outline-gray-3 bg-surface-gray-1 px-2.5 py-2 text-left hover:bg-surface-gray-2"
					@click="chooseFolder"
				>
					<span
						class="lucide-folder size-3.5 flex-none text-ink-gray-5"
						aria-hidden="true"
					/>
					<span class="min-w-0 flex-1 text-base-medium leading-4 text-ink-gray-9">{{ __("Choose a project folder to start") }}</span>
					<span class="flex-none text-base-medium text-ink-gray-6">{{ __("Browse…") }}</span>
				</button>
				<div v-if="imageTiles.length" class="flex flex-wrap gap-1.5" :class="rounded ? 'px-1.5 pt-1.5' : 'px-1 pt-0.5'">
					<figure
						v-for="{ item, i } in imageTiles"
						:key="item.key"
						class="group/attachment relative h-[72px] w-[72px] flex-none overflow-hidden rounded-6 border border-outline-gray-2 bg-surface-base shadow-sm"
						:title="item.name"
					>
						<button class="block h-full w-full cursor-zoom-in" :aria-label="__('View {0}', [item.name])" @click="view(item)">
							<img :src="item.previewUrl" :alt="item.name" class="h-full w-full object-cover" />
						</button>
						<button
							class="absolute right-1 top-1 grid h-5 w-5 place-items-center rounded-full border border-outline-gray-2 bg-surface-base/90 text-ink-gray-6 opacity-90 backdrop-blur-sm transition hover:bg-surface-gray-2 hover:text-ink-gray-9 group-hover/attachment:opacity-100"
							:class="rounded && 'after:absolute after:-inset-2'"
							:title="__('Remove attachment')"
							:aria-label="__('Remove {0}', [item.name])"
							:disabled="locked"
							@click="removeAttachment(i)"
						>
							<span class="lucide-x size-3" aria-hidden="true" />
						</button>
						<span v-if="item.preparing" class="pointer-events-none absolute bottom-1 left-1 rounded bg-surface-base/90 p-1" :aria-label="__('Preparing {0}', [item.name])" role="status">
							<span
								class="lucide-loader-circle size-3.5 animate-spin"
								aria-hidden="true"
							/>
						</span>
					</figure>
				</div>
				<div v-if="codeRefs.length || quotes.length || fileChips.length" class="flex flex-wrap items-center gap-1.5" :class="rounded ? 'px-1.5 pt-1.5' : 'px-1 pt-0.5'">
					<span
						v-for="(ref, i) in codeRefs"
						:key="`${ref.path}:${ref.start}-${ref.end}`"
						:class="chipClass"
						:title="`${ref.rel}:${ref.start}-${ref.end}`"
					>
						<span :class="chipIconClass"><span class="lucide-code size-3.5" aria-hidden="true" /></span>
						<span class="min-w-0 truncate text-base-medium text-ink-gray-8">{{ codeRefLabel(ref) }}</span>
						<button :class="chipRemoveClass" :title="__('Remove reference')" :disabled="locked" @click="(flow.removeCodeRef(i), giveRoundFocusBack())">
							<span class="lucide-x size-3" aria-hidden="true" />
						</button>
					</span>
					<span v-for="(quote, i) in quotes" :key="`quote:${i}`" :class="chipClass" :title="quote">
						<span :class="chipIconClass"><span class="lucide-align-left size-3.5" aria-hidden="true" /></span>
						<span class="min-w-0 truncate text-base-medium text-ink-gray-8">{{ quoteLabel(quote) }}</span>
						<button :class="chipRemoveClass" :title="__('Remove quote')" :disabled="locked" @click="(flow.removeQuote(i), giveRoundFocusBack())">
							<span class="lucide-x size-3" aria-hidden="true" />
						</button>
					</span>
					<span v-for="{ item, i } in fileChips" :key="item.key" :class="chipClass" :title="item.name">
						<span v-if="item.preparing" :class="chipIconClass" :aria-label="__('Preparing {0}', [item.name])" role="status">
							<span
								class="lucide-loader-circle size-3.5 animate-spin"
								aria-hidden="true"
							/>
						</span>
						<span v-else :class="chipIconClass">
							<span
								class="size-3.5"
								:class="item.kind === 'image' ? 'lucide-image' : 'lucide-file-text'"
								aria-hidden="true"
							/>
						</span>
						<span class="min-w-0 flex-1 truncate text-base-medium text-ink-gray-8">{{ item.name }}</span>
						<button
							:class="chipRemoveClass"
							:title="__('Remove attachment')"
							:aria-label="__('Remove {0}', [item.name])"
							:disabled="locked"
							@click="removeAttachment(i)"
						>
							<span class="lucide-x size-3" aria-hidden="true" />
						</button>
					</span>
				</div>
				<div v-for="item in attachments.filter((item) => item.error)" :key="item.key" class="text-base text-ink-red-6" :class="rounded ? 'px-3 pt-1' : 'px-1'">
					{{ __("Could not prepare {0}: {1}", [item.name, item.error]) }}
					<button class="underline" :disabled="locked" :aria-label="__('Retry {0}', [item.name])" @click="prepareAttachment(item)">{{ __("Retry") }}</button>
				</div>
				<!-- the chat's text size in a narrow frame. It rises over an open list's click-catcher, so
				     clicking back into it keeps the list. -->
				<div class="flow-draft relative" :class="[listOpen ? 'z-20' : '', inRow && 'order-1 min-w-0 flex-1', rounded && '-ml-1.5 py-[7px]']">
					<div
						v-if="skillParts"
						aria-hidden="true"
						class="pointer-events-none absolute overflow-hidden whitespace-pre-wrap break-words px-1.5 text-md leading-relaxed text-transparent max-sm:text-[length:var(--flow-chat-text,15px)]"
						:class="rounded ? 'inset-x-0 inset-y-[7px]' : 'inset-0 pt-1'"
					>
						<div :style="{ transform: `translateY(-${textScrollTop}px)` }">
							<span v-for="(part, i) in skillParts" :key="i" :class="part.skill ? 'text-ink-blue-6' : 'text-ink-gray-9'">{{ part.text }}</span>
						</div>
					</div>
					<component
						v-if="ComposerInput"
						:is="ComposerInput"
						ref="box"
						data-flow-box
						v-model="text"
						:disabled="disabled || locked"
						:placeholder="placeholder"
						:one-line="inRow"
						:tall="tall"
						@keydown.capture="handleEditorEvent($event, onKey)"
						@paste.capture="handleEditorEvent($event, onPaste)"
						@select="syncCaret"
					/>
					<textarea
						v-else
						ref="box"
						data-flow-box
						v-model="text"
						rows="1"
						:disabled="locked"
						:placeholder="placeholder"
						style="caret-color: var(--ink-gray-9)"
						class="relative max-h-40 w-full resize-none border-0 bg-transparent px-1.5 text-md leading-relaxed outline-none placeholder:text-ink-gray-4 focus:ring-0 max-sm:text-[length:var(--flow-chat-text,15px)] dark:placeholder:text-ink-gray-6"
						:class="[skillParts ? 'text-transparent' : 'text-ink-gray-9', rounded ? 'block py-0 placeholder:truncate' : inRow ? 'block py-0' : tall ? 'min-h-[50px] py-1' : 'min-h-[62px] pt-1']"
						@keydown="onKey"
						@paste="onPaste"
						@scroll="textScrollTop = $event.currentTarget.scrollTop"
						@input="syncCaret"
						@keyup="syncCaret"
						@click="syncCaret"
						@select="syncCaret"
					/>
				</div>
				<input
					ref="fileInput"
					type="file"
					multiple
					:accept="imagesOnly ? IMAGE_ACCEPT : undefined"
					class="hidden"
					@change="onFilesPicked"
				/>
				<!-- the host's "+" page is gone by the time the camera or the photos answer, so these stand here -->
				<template v-if="rounded">
					<input ref="cameraInput" type="file" accept="image/*" capture="environment" class="hidden" @change="onFilesPicked" />
					<input ref="photosInput" type="file" multiple :accept="IMAGE_ACCEPT" class="hidden" @change="onFilesPicked" />
				</template>
				<div v-if="visionWarning" class="text-base text-ink-amber-6" :class="rounded ? 'px-3 pt-1' : 'px-1'">
					{{ __("The selected model cannot view images. Switch to a vision-capable model before sending.") }}
				</div>
				<!-- a host with more to say than the store's line fills this; empty, it keeps the line -->
				<slot name="model-warning">
					<div v-if="modelWarning" class="text-base text-ink-gray-5" :class="rounded ? 'px-3 pt-1' : 'px-1'">{{ modelWarning }}</div>
				</slot>
				<!-- a tooltip opens on hover or keyboard focus, not when a closed menu hands focus back -->
				<TooltipProvider :delay-duration="500" ignore-non-keyboard-focus>
					<!-- empty, the row lends the box its middle: the + left, the rest after the text -->
					<div :class="inRow ? 'flow-one-line contents' : 'flex min-w-0 items-center gap-1'">
						<!-- attach files; with a host's lists (`plusLists`), a menu: attach, then a row a list,
						     whose list opens beside it on hover (in its place in a narrow frame) -->
						<span class="relative flex-none">
							<Tooltip :text="plusMenu ? '' : opensMenu() ? __('Add') : attachLabel">
								<button
									ref="plusButton"
									class="grid flex-none place-items-center text-ink-gray-6 hover:bg-surface-gray-2 hover:text-ink-gray-9 dark:text-ink-gray-8"
									:class="[plusMenu && 'bg-surface-gray-2', buttonSize]"
									:aria-label="opensMenu() ? __('Add') : attachLabel"
									:aria-expanded="opensMenu() ? plusMenu : undefined"
									:disabled="locked"
									@mousedown="rounded && $event.preventDefault()"
									@click="opensMenu() ? (plusMenu ? closePlusMenu() : (plusMenu = true)) : openFilePicker()"
								>
									<span :class="[rounded ? 'size-5' : 'size-4', opensMenu() ? 'lucide-plus' : 'lucide-paperclip']" aria-hidden="true" />
								</button>
							</Tooltip>
							<PalettePanel
								v-if="plusMenu && !hostPlus() && !(plusSub && layout.narrow)"
								:title="__('Add')"
								dropdown
								align="left"
								:width="PLUS_WIDTH"
								:passive="!!plusSub"
								@close="closePlusMenu"
							>
								<div class="p-1">
									<button data-palette-item class="flow-palette-row" @pointerenter="plusSub = null" @click="attachFromMenu">
										<span class="lucide-paperclip size-4 flex-none" aria-hidden="true" />
										<span class="min-w-0 flex-1 truncate">{{ attachLabel }}</span>
									</button>
									<button
										v-for="row in plusRows"
										:key="row.id"
										data-palette-item
										class="flow-palette-row"
										:aria-expanded="plusSub === row.id"
										@pointerenter="layout.narrow || (plusSub = row.id)"
										@click="plusSub = row.id"
									>
										<span class="size-4 flex-none" :class="row.icon" aria-hidden="true" />
										<span class="min-w-0 flex-1 truncate">{{ row.label }}</span>
										<span class="lucide-chevron-right flow-palette-hint size-4 flex-none" aria-hidden="true" />
									</button>
								</div>
							</PalettePanel>
							<!-- the host's list for the row; `insert` puts a word in the draft at the caret, as the
							     "/" list does -->
							<slot
								v-if="plusMenu && plusSub"
								name="plus-list"
								:id="plusSub"
								:beside="layout.narrow ? 0 : PLUS_WIDTH + 4"
								:close="closePlusMenu"
								:insert="insertFromMenu"
							/>
						</span>
						<!-- a host's own buttons beside the +, such as a new chat's pickers; `starting` until the
						     first message goes out, `tall` while the box is roomier -->
						<div :class="hostRow">
							<slot name="tools" :starting="starting" :tall="tall" :insert="insertFromMenu" />
						</div>
						<span v-if="modeAtModel" :class="spacerClass" />

						<!-- approval mode, its icon and name; its list hangs from it. A narrow frame shows the
						     icon alone, which its list explains. A host may put a new chat's by the model, on the right -->
						<span v-if="modes.length" class="relative flex-none">
							<Tooltip :text="modeMenu ? '' : layout.narrow ? __('Approval mode: {0}', [modeLabel]) : __('Approval mode')">
								<button
									ref="modeButton"
									class="flex items-center gap-1.5 whitespace-nowrap text-base text-ink-gray-7 hover:bg-surface-gray-2 dark:text-ink-gray-8"
									:class="[
										modeMenu ? 'bg-surface-gray-2' : '',
										layout.narrow ? `${buttonSize} justify-center` : `${tall ? 'h-8' : 'h-7'} rounded-5 px-2`,
									]"
									:aria-label="__('Approval mode: {0}', [modeLabel])"
									:aria-expanded="modeMenu"
									@click="modeMenu ? closeModeMenu() : (modeMenu = true)"
								>
									<span
										class="size-4 flex-none"
										:class="MODE_ICONS[currentMode] ?? 'lucide-lock'"
										aria-hidden="true"
									/>
									<template v-if="!layout.narrow">{{ modeLabel }}</template>
								</button>
							</Tooltip>
							<!-- a row a mode, what it does under its name and the tick centred beside both; wide
							     enough for a description to keep to one line by the tick -->
							<PalettePanel
								v-if="modeMenu"
								:title="__('Approval mode')"
								dropdown
								:align="modeAtModel ? 'right' : 'left'"
								:width="344"
								@close="closeModeMenu"
							>
								<div class="p-1">
									<button
										v-for="m in modes"
										:key="m.id"
										data-palette-item
										:aria-current="currentMode === m.id ? 'true' : undefined"
										class="flow-palette-row !py-1.5"
										@click="chooseMode(m.id)"
									>
										<span
											class="size-4 flex-none"
											:class="MODE_ICONS[m.id] ?? 'lucide-lock'"
											aria-hidden="true"
										/>
										<span class="min-w-0 flex-1">
											<span class="block truncate">{{ m.label }}</span>
											<span class="flow-palette-hint block text-sm leading-snug">{{ m.desc }}</span>
										</span>
										<span
											v-if="currentMode === m.id"
											class="lucide-check size-4 flex-none"
											aria-hidden="true"
										/>
									</button>
								</div>
							</PalettePanel>
						</span>

						<span v-if="!modeAtModel" :class="spacerClass" />

						<!-- the pickers, by the send button; a host adds its own around the model button. A round box
						     leaves them to the host's "+" -->
						<div v-if="!hostPlus()" :class="hostRow">
							<slot name="toolbar" :open-palette="openPalette">
								<ModelButton :providers="has('providers')" :thinking="has('thinking')" :tall="tall" @open="openPalette" />
							</slot>
						</div>

						<!-- Queue or Steer, by a right click or a long press while the button says Queue. The menu hangs
						     on a mark over the button, which takes no press of its own -->
						<span
							v-if="!rounded || submitting || stops || canSend"
							ref="anchor"
							class="relative flex flex-none select-none [-webkit-touch-callout:none]"
							:class="!rounded && 'ml-1'"
							@pointerdown="pressStart"
							@pointermove="pressMove"
							@pointerup="pressEnd"
							@pointercancel="pressEnd"
							@contextmenu="menuOnButton"
							@keydown="swallowClick = false"
						>
							<Dropdown v-model:open="choosing" side="top" align="end" :offset="choicesGap" :options="choices">
								<template #trigger>
									<span class="pointer-events-none absolute inset-0" aria-hidden="true" />
								</template>
							</Dropdown>
							<Tooltip :text="choosing ? '' : stops ? __('Stop') : queues ? __('Queue') : canSend ? __('Send') : ''">
								<!-- a phone's return key starts a new line, so it has no keys to name -->
								<template v-if="queues && !choosing && !layout.phone" #content>
									<span class="flex flex-col gap-1">
										<span class="flex items-center justify-between gap-3">{{ __("Queue") }}<KeyboardShortcut combo="Enter" /></span>
										<span v-if="!compacting" class="flex items-center justify-between gap-3">{{ __("Steer") }}<KeyboardShortcut combo="Mod+Enter" /></span>
									</span>
								</template>
								<button
									class="grid flex-none place-items-center"
									:class="[
										buttonSize,
										stops || canSend || submitting
											? 'bg-surface-gray-10 text-ink-base hover:opacity-90'
											: 'pointer-events-none bg-surface-gray-3 text-ink-gray-4',
									]"
									:aria-label="stops ? __('Stop') : queues ? __('Queue') : __('Send')"
									:disabled="!stops && !canSend"
									:aria-busy="submitting"
									@click="pressSend"
									@keydown.enter="ignoreHeld"
								>
									<span v-if="submitting" class="lucide-loader-circle animate-spin" :class="iconSize" aria-hidden="true" />
									<span v-else-if="stops" class="h-[11px] w-[11px] rounded-[2px] bg-current" />
									<span v-else-if="queues" class="lucide-list-plus" :class="iconSize" aria-hidden="true" />
									<span v-else class="lucide-arrow-up" :class="iconSize" aria-hidden="true" />
								</button>
							</Tooltip>
						</span>
					</div>
				</TooltipProvider>
			</fieldset>
			<!-- a new chat's folder and preset, until its first message goes out: a bar under the box,
			     its lists opening below it while the box sits mid-page -->
			<div
				v-if="startCwd"
				class="flow-start-surface flex min-w-0 items-center gap-3 rounded-b-6 p-1.5 text-base text-ink-gray-7 dark:text-ink-gray-8"
				:class="rounded ? 'mx-6' : 'mx-3.5'"
			>
				<button
					class="flex h-6 min-w-0 items-center gap-1.5 rounded-5 px-2 hover:text-ink-gray-9"
					:title="__('Change working directory')"
					:disabled="disabled"
					@click="chooseFolder"
				>
					<span class="lucide-folder size-3.5 flex-none" aria-hidden="true" />
					<span class="truncate">{{ flow.folderName(startCwd) }}</span>
				</button>
				<PresetButton :disabled="disabled" :below="!!lift" />
			</div>
			<!-- a host's line under the box, such as a new chat's note -->
			<slot name="below" :starting="starting" />
			<!-- what the "+" of a round box opens, for the host to draw -->
			<slot
				v-if="rounded"
				name="plus"
				:open="plusMenu"
				:close="() => closePlusMenu(false)"
				:camera="() => cameraInput?.click()"
				:photos="() => photosInput?.click()"
				:files="openFilePicker"
				:insert="insertFromMenu"
				:open-palette="(view) => (closePlusMenu(false), openPalette(view))"
			/>
			<ImageViewer v-if="viewer" :src="viewer.previewUrl" :alt="viewer.name" @close="viewer = null" />
		</div>
	</div>
</template>

<script setup>
import { computed, inject, nextTick, onBeforeUnmount, onMounted, ref, useSlots, watch } from "vue"
import { Dropdown, KeyboardShortcut, Tooltip } from "frappe-ui"
import { TooltipProvider } from "reka-ui"

import { layout } from "../layout.js"
import {
	APPROVAL_MODES,
	approvalMode,
	approvalToAnswer,
	subagentTitle,
	codeRefLabel,
	quoteBlock,
	skillSegments,
	splitCodeRefs,
	splitQuotes,
} from "../transcript.js"
import { __ } from "../translate.js"
import ApprovalCard from "./ApprovalCard.vue"
import FileMentionPalette from "./FileMentionPalette.vue"
import ImageViewer from "./ImageViewer.vue"
import ModelButton from "./ModelButton.vue"
import ModelPalette from "./ModelPalette.vue"
import PalettePanel from "./PalettePanel.vue"
import PresetButton from "./PresetButton.vue"
import ProvidersDialog from "./ProvidersDialog.vue"
import ThinkingPalette from "./ThinkingPalette.vue"

// Hosts without a filesystem trim the composer to what their client serves.
const props = defineProps({
	// slash commands offered, in order: names, or a host's own { name, label, icon, hint, view }
	// that opens its palette slot on `view`; null = all built-ins
	commands: { type: Array, default: null },
	mentions: { type: Boolean, default: true }, // "@" file mentions
	// the daemon stores images only; a host that stages uploads itself takes any file
	imagesOnly: { type: Boolean, default: true },
	placeholder: { type: String, default: () => __("Ask flow…") },
	modes: { type: Array, default: () => APPROVAL_MODES }, // [{ id, label, desc }] in the host's words
	disabled: { type: Boolean, default: false }, // shown but inert, e.g. until the host's setup is done
	// the + menu's lists after Attach: [{ id, label, icon, startedOnly }], each drawn by the host's
	// `plus-list` slot; a new chat has its own buttons for those `startedOnly`, in the `tools` slot
	plusLists: { type: Array, default: () => [] },
	// a new chat's approval mode on the right, by the model, rather than by the +
	newChatModeRight: { type: Boolean, default: false },
	// on a page with one conversation: the name under which this browser keeps the words and the quotes
	// that were not sent, so that a reload loses neither
	keepAs: { type: String, default: null },
	// in a narrow frame, one round line that grows with the words; with a `plus` slot its "+" is the host's
	// and the `toolbar` leaves the box
	round: { type: Boolean, default: false },
})
const slots = useSlots()
const rounded = computed(() => props.round && layout.narrow)

const flow = inject("flow")
const lift = inject("composerLift", ref(0))
// only a new chat's first message carries the box down with motion; opening a chat puts it in place.
// The move runs as a transform, off the main thread, so the thread's first render can't stall it
const gliding = ref(false)
const dock = ref(null)
watch(
	lift,
	(now, was) => {
		if (now || !was || !gliding.value || matchMedia("(prefers-reduced-motion: reduce)").matches) return
		dock.value?.animate([{ transform: `translateY(${-was}px)` }, { transform: "none" }], { duration: 300, easing: "ease-out" })
	},
	{ flush: "post" },
)
const skillsEnabled = computed(() => flow.options.skillsEnabled !== false)

const text = ref("")
// The host editor exposes focus(), selectionStart and setSelectionRange() in Markdown offsets.
// Forward data-flow-box and capture listeners to the editable, and emit select when the caret moves.
const ComposerInput = inject("flowComposerInput", null)
const box = ref(null)
const fileInput = ref(null)
const cameraInput = ref(null)
const photosInput = ref(null)
const attachments = ref([])
const viewer = ref(null)
const submitting = ref(false)
let submissions = 0
const locked = ref(false) // the box still holds the message going out
const fileDragging = inject("fileDragging", ref(false))
const textScrollTop = ref(0)
const caretPos = ref(0)
const mentionDismissed = ref(false)
let attachmentKey = 0
let previewGeneration = 0
const preparations = new Map()
let preparationQueue = Promise.resolve()

const SUPPORTED_IMAGE_TYPES = new Set(["image/png", "image/jpeg", "image/gif", "image/webp", "image/bmp"])
const IMAGE_ACCEPT = ".png,.jpg,.jpeg,.gif,.webp,.bmp,image/png,image/jpeg,image/gif,image/webp,image/bmp"

// the store owns the cap; blocking here just makes it visible before send time
function atAttachmentLimit() {
	const { maxAttachments } = flow.options
	if (attachments.value.length < maxAttachments) return false
	flow.notify(__("A message can carry at most {0} attachments.", [maxAttachments]), "error")
	return true
}

function isSupportedImage(file) {
	const mimeType = file.type.toLowerCase()
	return SUPPORTED_IMAGE_TYPES.has(mimeType) || (!mimeType && /\.(png|jpe?g|gif|webp|bmp)$/i.test(file.name))
}

function addLocalFiles(files) {
	for (const file of files) {
		if (atAttachmentLimit()) return
		const image = isSupportedImage(file)
		if (props.imagesOnly && !image) {
			flow.notify(__("Flow currently supports PNG, JPEG, GIF, WebP, and BMP images only."), "error")
			continue
		}
		if (attachments.value.some((item) => item.file && item.file.name === file.name && item.file.size === file.size)) continue
		attachments.value.push({
			key: `local:${attachmentKey++}`,
			name: file.name,
			kind: image ? "image" : "file",
			file,
			previewUrl: image ? URL.createObjectURL(file) : null,
		})
		if (flow.prepareAttachment) void prepareAttachment(attachments.value.at(-1))
	}
}

function discardAttachment(item) {
	if (item.id && item.file && flow.discardAttachments) {
		void flow.discardAttachments([item.id]).catch(() => {})
	}
}

function prepareAttachment(item) {
	if (preparations.has(item.key)) return preparations.get(item.key)
	item.preparing = true
	item.error = null
	// Avoid running OCR for a whole batch of large files at once.
	const pending = preparationQueue.then(async () => {
		try {
			if (!attachments.value.includes(item)) return
			const prepared = await flow.prepareAttachment(item.file, currentModel.value)
			Object.assign(item, prepared)
			if (!attachments.value.includes(item)) discardAttachment(item)
		} catch (error) {
			item.error = error.message || __("Please try again.")
		} finally {
			item.preparing = false
			preparations.delete(item.key)
		}
	})
	preparationQueue = pending
	preparations.set(item.key, pending)
	return pending
}

function revokePreview(item) {
	if (item?.previewUrl) URL.revokeObjectURL(item.previewUrl)
}

function clearAttachments(discard = true) {
	previewGeneration++
	viewer.value = null
	for (const item of attachments.value) {
		revokePreview(item)
		if (discard) discardAttachment(item)
	}
	attachments.value = []
}

async function loadStoredPreviews(items, sessionId, generation) {
	await Promise.all(
		items.map(async (item) => {
			if (item.kind !== "image" || !item.id) return
			const previewUrl = await flow.attachmentPreview(sessionId, item.id)
			if (!previewUrl) return
			const current = attachments.value.find((candidate) => candidate.key === item.key)
			if (generation !== previewGeneration || flow.state.sessionId !== sessionId || !current) {
				URL.revokeObjectURL(previewUrl)
				return
			}
			current.previewUrl = previewUrl
		}),
	)
}

function openFilePicker() {
	fileInput.value?.click()
}

// a host with a viewer of its own gets all the pictures here, and which one was pressed; its `false` leaves it to Flow's
function view(item) {
	const shown = imageTiles.value.map((tile) => tile.item)
	const pictures = shown.map(({ previewUrl, name }) => ({ src: previewUrl, name }))
	const { openPictures } = flow.options
	if (!openPictures || openPictures(pictures, shown.indexOf(item)) === false) viewer.value = item
}

function onFilesPicked(event) {
	addLocalFiles([...event.target.files])
	event.target.value = ""
	// the file dialog moved focus off the textarea; typing should resume immediately
	nextTick(giveFocusBack)
}

function handleEditorEvent(event, handle) {
	if (locked.value || props.disabled) return
	handle(event)
	// An editor may still insert a paragraph or image after preventDefault().
	if (event.defaultPrevented) event.stopPropagation()
}

function onPaste(event) {
	const data = event.clipboardData
	const images = [...(data?.items ?? [])]
		.filter((item) => item.kind === "file" && item.type.startsWith("image/"))
		.map((item) => item.getAsFile())
		.filter(Boolean)
	if (!images.length) return
	// a spreadsheet or document range brings a picture of itself along: the text is what was
	// copied. A copied file or web image has no text in its HTML.
	if (data.getData("text/plain").trim() && data.getData("text/html").replace(/<[^>]*>/g, "").trim()) return
	event.preventDefault()
	addLocalFiles(images)
}

function removeAttachment(index) {
	const [removed] = attachments.value.splice(index, 1)
	revokePreview(removed)
	discardAttachment(removed)
	nextTick(giveFocusBack)
}

// plain DOM selectionStart reads aren't reactive on their own (arrow keys, clicks) —
// resync it explicitly so the @-mention computed below can see caret moves
function syncCaret() {
	caretPos.value = box.value?.selectionStart ?? text.value.length
}

// the word being typed when it starts with `sigil`: the nearest one at or before the
// caret that starts a word (line/word start, or preceded by whitespace) with no
// whitespace between it and the caret
function wordAtCaret(sigil) {
	const head = text.value.slice(0, caretPos.value)
	const at = head.lastIndexOf(sigil)
	if (at === -1) return null
	const query = head.slice(at + 1)
	if (/\s/.test(query)) return null
	if (at > 0 && !/\s/.test(head[at - 1])) return null
	return { start: at, query }
}

// an active @-mention
const mention = computed(() => (props.mentions ? wordAtCaret("@") : null))
const mentionActive = computed(() => !!mention.value && !mentionDismissed.value)
// a fresh "@" re-arms the picker even if a previous one was dismissed with Escape
watch(
	() => mention.value?.start,
	(start) => {
		if (start !== undefined) mentionDismissed.value = false
	},
)

function pickMention(path) {
	if (!replaceMention("")) return
	if (!attachments.value.some((item) => item.mentionPath === path) && !atAttachmentLimit()) {
		attachments.value.push({
			key: `mention:${attachmentKey++}`,
			name: path,
			kind: "file",
			mentionPath: path,
		})
	}
}

// puts `word` in place of the whole "@word" the caret sits in, not just its "@"-to-caret
// prefix — picking mid-word (caret moved back into the query) must not strand the tail
function replaceMention(word) {
	const m = mention.value
	if (!m) return false
	const queryEnd = m.start + 1 + m.query.length
	const tailLength = text.value.slice(queryEnd).match(/^\S*/)[0].length
	text.value = text.value.slice(0, m.start) + word + text.value.slice(queryEnd + tailLength)
	const caret = m.start + word.length
	nextTick(() => {
		box.value?.focus()
		box.value?.setSelectionRange(caret, caret)
		syncCaret()
	})
	return true
}

// the palette is one stacked surface: commands is the root page, models,
// thinking and providers (and a host's own) are sub-pages whose back arrow returns to it.
// A sub-page opened from a "/command" that is all the box holds searches with the composer:
// the text after the "/" is its query, Backspace on the bare "/" goes back, and the "/…" goes
// when the page closes. Opened from the head of a draft, it leaves the draft be.
const paletteView = ref(null) // null | "commands" | "models" | "thinking" | "providers"
const subSearch = ref(false)
const subPage = computed(() => !!paletteView.value && paletteView.value !== "commands")
const subQuery = computed(() => (subSearch.value && text.value.startsWith("/") ? text.value.slice(1) : ""))
const stack = ref(null)

function closePalettes() {
	const searched = subPage.value && subSearch.value
	paletteView.value = null
	subSearch.value = false
	if (searched) prefill("", giveFocusBack)
	else if (slash.value) slashDismissed.value = true
	nextTick(giveFocusBack)
}

function openCommands() {
	// back to the "/" a sub-page searched from, whose list is the commands again, though
	// Escape had put that "/"'s list away before a toolbar picker took it over
	if (subSearch.value) {
		subSearch.value = false
		paletteView.value = null
		slashDismissed.value = false
		prefill("/", giveFocusBack)
	} else paletteView.value = "commands"
	if (skillsEnabled.value) void flow.loadSkills?.()
	nextTick(giveFocusBack)
}

// typing a normal message dismisses a commands page left open by back-navigation
watch(text, (value) => {
	if (paletteView.value === "commands" && value && !slash.value) paletteView.value = null
	// a sub-page's search cut away with its "/" (select all, cut): the page goes too
	if (subSearch.value && !value.startsWith("/")) {
		subSearch.value = false
		paletteView.value = null
	}
})

// grow with content (wrapped lines included) up to the CSS max-height, then scroll
function autosize() {
	const el = ComposerInput ? box.value?.$el : box.value
	if (!el) return
	if (!ComposerInput) {
		el.style.height = "auto"
		el.style.height = `${el.scrollHeight}px`
		textScrollTop.value = el.scrollTop
	}
	// a draft of one line stays in the button row: the box changes its layout only when the words wrap or break, and
	// goes back when it is empty, so that a letter typed and deleted does not make it jump
	if (!text.value) grown.value = false
	else if (oneLine.value && el.scrollHeight > parseFloat(window.getComputedStyle?.(el).lineHeight) * 1.5) grown.value = true
}
watch(text, () => nextTick(autosize))
onMounted(autosize)

// hands land on the keyboard, not the mouse: focus on load and whenever the
// conversation changes (open, switch, new chat), unless the page said it asks first (`autofocus` of FlowChat)
const autofocus = inject("flowAutofocus", ref(true))
onMounted(() => {
	if (autofocus.value) box.value?.focus()
})
const focusBox = () => box.value?.focus()
// On a phone the focus raises the keyboard. So in a round box what does not begin typing gives it back only
// where the box had it before the press, or where a key pressed the button: no touch keyboard is in use then.
// What a press opened, or a send that locks the box, took it from there
let hadFocus = autofocus.value
function boxHasFocus() {
	const el = box.value?.$el ?? box.value
	return !!el?.contains(el.getRootNode().activeElement)
}
const giveFocusBack = () => (!rounded.value || hadFocus) && focusBox()
// after a press that takes its own button away, which outside a round box leaves the focus alone
const giveRoundFocusBack = () => rounded.value && nextTick(giveFocusBack)
function noteFocus(e) {
	if (plusMenu.value || choosing.value) return
	const path = e.composedPath()
	const key = e.type === "keydown"
	const inside = path.includes(dock.value)
	const onButton = key && inside && !!path[0].closest?.("button")
	if (locked.value && !onButton && (key || inside)) return
	hadFocus = onButton || boxHasFocus()
}
onMounted(() => {
	for (const type of ["pointerdown", "keydown"]) window.addEventListener(type, noteFocus, true)
})
onBeforeUnmount(() => {
	for (const type of ["pointerdown", "keydown"]) window.removeEventListener(type, noteFocus, true)
})
onBeforeUnmount(() => clearAttachments(!locked.value))
watch(
	() => flow.state.sessionId,
	() => {
		// a chat just created by a send opens with that message still on its way: not a switch
		if (!flow.state.conversation.sending.length) {
			clearAttachments()
			flow.clearCodeRefs()
			flow.clearQuotes()
		}
		if (autofocus.value) nextTick(() => box.value?.focus())
	},
)

const modeMenu = ref(false)
const modeButton = ref(null)

// the + menu: attach, then the host's lists (agent, skills), those for a new chat only while it is one
const PLUS_WIDTH = 176
const plusMenu = ref(false)
const plusSub = ref(null)
const plusButton = ref(null)
const modeAtModel = computed(() => props.newChatModeRight && starting.value)
const plusRows = computed(() => props.plusLists.filter((row) => !row.startedOnly || !starting.value))
// not computed: slots are not reactive, a render or a press reads them as they are
const hostPlus = () => rounded.value && !!slots.plus
const opensMenu = () => hostPlus() || plusRows.value.length > 0
watch(rounded, () => closePlusMenu(false))
const attachLabel = computed(() => (props.imagesOnly ? __("Attach images") : __("Attach files")))

function closePlusMenu(refocus = true) {
	plusMenu.value = false
	plusSub.value = null
	if (refocus) nextTick(() => plusButton.value?.focus())
}

function attachFromMenu() {
	closePlusMenu(false)
	openFilePicker()
}

// the draft takes the focus
function insertFromMenu(word) {
	closePlusMenu(false)
	replaceSlash(word)
}

// a toolbar picker: with nothing typed the composer is its search, as from a "/"
function openPalette(view) {
	paletteView.value = view
	if (!text.value || text.value === "/") {
		prefill("/", giveFocusBack)
		subSearch.value = true
	}
	nextTick(giveFocusBack)
}

async function chooseFolder() {
	const path = await flow.pickFolder()
	if (!path) return
	// a running session's cwd is frozen; the new folder applies from the next chat
	if (flow.state.sessionId) flow.startNewChat({ cwd: path })
	else flow.setCwd(path)
}

const COMMANDS = [
	{ name: "model", label: __("Model"), icon: "lucide-cpu", hint: __("Choose the model"), stacked: true, run: () => (paletteView.value = "models") },
	{ name: "thinking", label: __("Thinking"), icon: "lucide-zap", hint: __("Set the reasoning effort"), stacked: true, run: () => (paletteView.value = "thinking") },
	{ name: "providers", label: __("Providers"), icon: "lucide-key", hint: __("Connect model providers"), stacked: true, run: () => (paletteView.value = "providers") },
	{ name: "transcript", label: __("Transcript"), icon: "lucide-list", hint: __("Every step and what it cost in tokens"), run: () => flow.setTranscriptOpen(true) },
	{ name: "new", label: __("New chat"), icon: "lucide-plus", hint: __("Start a fresh conversation"), run: () => flow.startNewChat() },
	{ name: "rewind", label: __("Rewind"), icon: "lucide-rotate-ccw", hint: __("Branch from before your last message"), run: rewind },
	{ name: "compact", label: __("Compact"), icon: "lucide-minimize-2", hint: __("Summarize and shrink context"), run: () => flow.compact() },
	{ name: "reload", label: __("Reload extensions"), icon: "lucide-refresh-cw", hint: __("Re-import server extensions"), run: () => flow.reloadExtensions() },
	{ name: "abort", label: __("Abort"), icon: "lucide-square", hint: __("Interrupt the running turn"), run: () => flow.abort() },
	{ name: "settings", label: __("Settings"), icon: "lucide-settings", hint: __("Custom instructions, defaults and theme"), run: () => flow.setSettingsOpen(true) },
	// typed only, "/cwd <path>": the way in that the folder notice names on a host with no folder dialog
	{ name: "cwd", hidden: true, run: cwdCommand },
]
const enabledCommands = computed(() =>
	(props.commands
		? props.commands
				.map((entry) =>
					typeof entry === "string"
						? COMMANDS.find((c) => c.name === entry)
						: { ...entry, stacked: true, run: () => (paletteView.value = entry.view) },
				)
				.filter(Boolean)
		: COMMANDS).filter((command) => command.name !== "rewind" || flow.capabilities?.rewind),
)
const has = (name) => enabledCommands.value.some((c) => c.name === name)

const skillCommands = computed(() =>
	(skillsEnabled.value ? flow.state.skills ?? [] : []).map((skill) => ({
		name: `skill:${skill.name}`,
		label: skill.name,
		icon: "lucide-book-open",
		hint: skill.description,
		skill: true,
	})),
)
// known skill commands show in blue wherever they sit
const skillParts = computed(() => {
	if (ComposerInput || !skillsEnabled.value) return null
	const parts = skillSegments(text.value, (flow.state.skills ?? []).map((skill) => skill.name))
	return parts.some((part) => part.skill) ? parts : null
})
const running = computed(() => flow.state.conversation.running)
const compacting = computed(() => flow.state.conversation.compacting)
// the thread says Working from the send on, and a host's queue takes a stop that early: it names the message
const working = computed(() => running.value || (!!flow.options?.queue && flow.state.conversation.sending?.some((item) => !item.waits)))
const approval = computed(() => {
	const conversation = flow.state.conversation
	const pending = approvalToAnswer(conversation)
	const index = pending?.calls.findIndex((call) => !(call.id in pending.answers)) ?? -1
	if (index === -1) return null
	return {
		call: pending.calls[index],
		position: index + 1,
		total: pending.calls.length,
		// a sub-agent's question says which sub-agent asks
		subagent: pending.subagentId ? (subagentTitle(conversation, pending.subagentId) ?? "") : null,
	}
})
// an answered call takes its card away, and the keyboard focus inside it: the box gets that
const card = ref(null)
watch(
	() => approval.value?.call.id,
	() => {
		if (card.value?.$el.contains(document.activeElement)) nextTick(giveFocusBack)
	},
)
const codeRefs = computed(() => flow.state.codeRefs)
const quotes = computed(() => flow.state.quotes)

// code and quotes that come back to the box, not picked just now
let returning = false
function comesBack(refs, quoted) {
	returning = true
	for (const ref of refs) flow.addCodeRef(ref.path, ref.start, ref.end)
	for (const quote of quoted) flow.addQuote(quote)
	nextTick(() => (returning = false))
}

if (props.keepAs) {
	let kept = null
	try {
		kept = JSON.parse(localStorage.getItem(props.keepAs))
	} catch {}
	text.value = kept?.text ?? ""
	// a conversation that opens clears what was quoted in the one before it
	const bringBack = () => {
		comesBack([], kept?.quotes ?? [])
		kept = null
	}
	if (flow.state.sessionId) bringBack()
	else watch(() => flow.state.sessionId, bringBack, { once: true })
	watch([text, () => [...quotes.value]], ([words, quoted]) => {
		if (kept) return // its quotes are still to come
		try {
			if (words || quoted.length) localStorage.setItem(props.keepAs, JSON.stringify({ text: words, quotes: quoted }))
			else localStorage.removeItem(props.keepAs)
		} catch {}
	})
}
// a quote is there to be answered
watch(
	() => quotes.value.length,
	(count, before) => count > before && nextTick(returning ? giveFocusBack : focusBox),
)
const quoteLabel = (quote) => quote.replace(/\s+/g, " ").slice(0, 120)
// "Add to chat" hands off to typing: pull focus as soon as a ref or quote arrives
watch(
	() => codeRefs.value.length + quotes.value.length,
	(count, prev) => {
		if (count > (prev ?? 0)) nextTick(returning ? giveFocusBack : focusBox)
	},
)
const refToken = (ref) => `@${ref.rel}:${ref.start}${ref.end !== ref.start ? `-${ref.end}` : ""}`
// images stage as full previews on their own row; code refs and files share one row of chips
const isImageTile = (item) => item.kind === "image" && !!item.previewUrl
const staged = (keep) => attachments.value.map((item, i) => ({ item, i })).filter(({ item }) => keep(item))
const imageTiles = computed(() => staged(isImageTile))
const fileChips = computed(() => staged((item) => !isImageTile(item)))
const chipClass = "flex h-8 max-w-[260px] items-center gap-2 rounded-6 border border-outline-gray-2 bg-surface-base pl-1 pr-1"
const chipIconClass = "grid h-6 w-6 flex-none place-items-center rounded-5 bg-surface-gray-1 text-ink-gray-6"
const chipRemoveClass = computed(
	() =>
		`grid h-5 w-5 flex-none place-items-center rounded-5 text-ink-gray-5 hover:bg-surface-gray-3 hover:text-ink-gray-8 ${rounded.value ? "relative after:absolute after:-inset-1.5" : ""}`,
)
// an existing session's cwd is frozen in its config; only new chats need one picked
const needsCwd = computed(() => flow.options.requireCwd && !flow.state.sessionId && !flow.state.prefs.cwd)
// a new chat, until its first message goes out, and its folder
const starting = computed(() => !flow.state.sessionId && !flow.state.conversation.sending.length)
// roomier while it sits mid-page; at the foot (a panel, a phone) it keeps one size, before and after
const tall = computed(() => !rounded.value && starting.value && !!lift.value)
const buttonSize = computed(() =>
	// 44px to a finger, 40 to the eye
	rounded.value ? "relative size-10 rounded-full after:absolute after:-inset-0.5" : tall.value ? "h-8 w-8 rounded-5" : "h-7 w-7 rounded-5",
)
// what a host puts in the row stands in the middle of a round box's 40px, whatever its height
const hostRow = computed(() => (rounded.value ? "flex h-10 min-w-0 items-center gap-1 empty:hidden" : "contents"))
const iconSize = computed(() => (rounded.value ? "size-5" : "size-4"))
// empty or of one line, the box is one line: the draft sits in the button row; more gives the text its own
const grown = ref(false)
const oneLine = computed(
	() =>
		!tall.value &&
		!grown.value &&
		!attachments.value.length &&
		!codeRefs.value.length &&
		!quotes.value.length &&
		!needsCwd.value &&
		!visionWarning.value &&
		!modelWarning.value,
)
// the draft sits between the buttons: always in a round box, which puts files and quotes in rows above
const inRow = computed(() => rounded.value || oneLine.value)
// the row's gaps keep to their width there, so the draft takes the room
const spacerClass = computed(() => (rounded.value ? "hidden" : oneLine.value ? "w-1 flex-none" : "min-w-2 flex-1"))
const startCwd = computed(() => {
	const cwd = flow.state.prefs?.cwd
	return cwd && cwd !== "." && starting.value ? cwd : null
})
const hasContent = computed(
	() => text.value.trim().length > 0 || attachments.value.length > 0 || codeRefs.value.length > 0 || quotes.value.length > 0,
)
const canSend = computed(() => !submitting.value && !needsCwd.value && hasContent.value)

const stops = computed(() => working.value && !submitting.value && !hasContent.value)
const queues = computed(() => working.value && !submitting.value && hasContent.value)
// A press can change what is under the pointer: a send turns the button into Stop, a Stop can hand the
// words back to send again, and rows move. So a press that comes within a moment of that does nothing but
// start the moment again. 500 ms is what Windows and macOS count as a double click unless set otherwise
const PRESS_GUARD_MS = 500
const since = { stop: -Infinity, send: -Infinity, line: -Infinity, rows: -Infinity }
const startMoment = (what) => (since[what] = performance.now())
function tooSoon(what) {
	const soon = performance.now() - since[what] < PRESS_GUARD_MS
	if (soon) startMoment(what)
	return soon
}

let stopPressed = false
async function stopTurn() {
	stopPressed = true
	await flow.abort()
	await nextTick() // what it hands back is in the box by now
	stopPressed = false
	giveRoundFocusBack()
}
const does = computed(() => (stops.value ? "stop" : !canSend.value ? "" : queues.value ? "queue" : "send"))
watch(does, (now) => {
	if (!stopPressed || !now || now === "stop") return
	stopPressed = false
	startMoment("send")
})

// Queue or Steer
const choosing = ref(false)
const choosable = computed(() => queues.value && !props.disabled)
const choose = (mode) => ((choosing.value = false), sendByClick(mode))
const choices = computed(() => [
	{ label: __("Queue"), onClick: () => choose("queue") },
	...(compacting.value ? [] : [{ label: __("Steer"), onClick: () => choose("steer") }]),
])
watch(choosable, (now) => !now && (choosing.value = false))
// the menu would leave the focus nowhere, so it goes back to the box. A phone's keyboard that was
// down stays down
const anchor = ref(null)
let refocus = false
watch(choosing, (now) => {
	if (!now) return void (refocus && nextTick(focusBox))
	const active = anchor.value.getRootNode().activeElement // the document's is only a shadow's host
	refocus = rounded.value ? hadFocus : !!anchor.value.closest("fieldset").contains(active)
})

const MENU_GAP_PX = 4
const MENU_REACH_PX = 100 // taller than the two choices on a phone
const stopRow = ref(null)
const choicesGap = ref(MENU_GAP_PX)
const LONG_PRESS_MS = 500
const PRESS_SLOP_PX = 10 // a resting finger is never still to the pixel
let pressed = null
let pressTimer = null
let swallowClick = false // the click that ends a long press, or that only closes the menu
function pressStart(e) {
	pressEnd()
	window.removeEventListener("pointerup", openChoices)
	swallowClick = choosing.value // a press while the menu is open only closes it
	choosing.value = false
	pressed = { x: e.clientX, y: e.clientY, mouse: e.pointerType === "mouse" }
	if (!pressed.mouse && choosable.value) pressTimer = setTimeout(openChoices, LONG_PRESS_MS)
}
function pressMove(e) {
	if (pressed && Math.hypot(e.clientX - pressed.x, e.clientY - pressed.y) > PRESS_SLOP_PX) pressEnd()
}
function pressEnd() {
	clearTimeout(pressTimer)
}
function openChoices() {
	pressEnd()
	window.removeEventListener("pointerup", openChoices)
	if (!choosable.value) return
	// right over the button it would hide the line's Stop, so within its reach it stands above the line
	const button = anchor.value.getBoundingClientRect()
	const line = stopRow.value.getBoundingClientRect()
	choicesGap.value = MENU_GAP_PX + (button.top - line.bottom < MENU_REACH_PX ? button.top - line.top : 0)
	swallowClick = true
	choosing.value = true
}
function menuOnButton(e) {
	if (!choosable.value) return
	e.preventDefault()
	// opened under a mouse button still held, the release would pick what it has drifted over
	if (pressed?.mouse && e.buttons) window.addEventListener("pointerup", openChoices, { once: true })
	else openChoices()
}
onBeforeUnmount(() => {
	pressEnd()
	window.removeEventListener("pointerup", openChoices)
})
function pressSend() {
	if (swallowClick) return void (swallowClick = false)
	if (stops.value) return void (tooSoon("stop") || stopTurn())
	if (!tooSoon("send")) sendByClick("queue")
}
// only a click can have a second one behind it: Stop holds from the first when a turn began by itself or by a key
function sendByClick(mode) {
	startMoment("stop")
	submit(mode)
}
const ignoreHeld = (e) => e.repeat && e.preventDefault()

// the line over the box: the turn's Stop while the button is not
const stopLine = computed(() => working.value && !stops.value)
function pressStopLine() {
	if (tooSoon("line")) return
	startMoment("line")
	startMoment("send")
	stopTurn()
}
watch(
	stopLine,
	(now, was) => {
		if (now) startMoment("line") // it comes up where a row's buttons were
		if (now || was) startMoment("rows") // they move as it comes and goes
	},
	{ immediate: true },
)

// Steering rows are read first
const queuedRows = computed(() => [...flow.state.queued].sort((a, b) => Boolean(b.steering) - Boolean(a.steering)))
// a press on any row but the first moves others
function pressRow(item, act) {
	if (tooSoon("rows")) return
	if (queuedRows.value.indexOf(item) > 0) startMoment("rows")
	act(item)
}

// inside a session the button reflects that session's live mode; outside, the
// preference new chats will be created with
const currentMode = computed(() => {
	if (!flow.state.sessionId) return flow.state.prefs.mode
	return approvalMode(flow.state.session?.config)
})
const modeLabel = computed(() => props.modes.find((m) => m.id === currentMode.value)?.label ?? currentMode.value)
// a narrow frame's mode button: tools locked behind a yes, or unlocked
const MODE_ICONS = { ask: "lucide-hand", auto: "lucide-shield-check", auto_approve: "lucide-shield-alert" }

const currentModel = computed(() => flow.state.conversation.model ?? flow.state.prefs.lastModel)
const currentImageSupport = computed(() => {
	if (flow.state.sessionId && flow.state.session) return flow.state.session.supports_images
	return flow.state.models.find((item) => item.name === currentModel.value)?.supports_images
})
const visionWarning = computed(
	() =>
		props.imagesOnly &&
		attachments.value.some((item) => item.kind === "image") &&
		currentImageSupport.value === false,
)
const modelWarning = computed(() => flow.modelWarning?.())
// its textarea's floor changes with it: fit the box again
watch([tall, inRow], () => nextTick(autosize))

// slash palette: the "/word" being typed anywhere, or a sub-page navigated back
// to the commands root. A space ("/cwd ") ends the word — the menu closes so
// Enter submits the command instead of re-picking it forever.
const slash = computed(() => wordAtCaret("/"))
const slashDismissed = ref(false)
// a fresh "/" re-arms the menu even if a previous one was dismissed with Escape
watch(
	() => slash.value?.start,
	(start) => {
		if (start !== undefined) slashDismissed.value = false
	},
)
// Load the invocable skills; without a session this previews without creating one. The slash
// is watched, not just the text: a typed "/" reaches the text before the caret passes it.
watch([slash, text], ([word, value]) => {
	if (skillsEnabled.value && (word || value.includes("/skill:"))) void flow.loadSkills?.()
})
// a new chat's load up front (an opened chat's come with it), so the first "/" list opens
// whole instead of growing when they arrive
watch(
	[() => flow.state.sessionId, () => flow.state.prefs?.cwd],
	([sid]) => {
		if (!sid && skillsEnabled.value) void flow.loadSkills?.()
	},
	{ immediate: true },
)
const atStart = (index) => !text.value.slice(0, index).trim()
// mid-message only skills are offered: they are part of the message, commands act on the app
const slashMidMessage = computed(() => !!slash.value && !atStart(slash.value.start))
const matches = computed(() => {
	const q = (slash.value?.query ?? "").toLowerCase()
	const commands = slashMidMessage.value ? [] : enabledCommands.value.filter((c) => !c.hidden && c.name.startsWith(q))
	// skills match with or without the "skill:" prefix, and sit in their own section
	const skills = skillCommands.value.filter(
		(c) => c.name.startsWith(q) || c.label.startsWith(q),
	)
	return [...commands, ...skills.map((c, i) => (i === 0 ? { ...c, section: __("Skills") } : c))]
})
// mid-message, a "/" no skill matches (a path, a fraction) opens nothing
const menuOpen = computed(
	() =>
		!subPage.value &&
		(enabledCommands.value.length > 0 || skillsEnabled.value) &&
		(paletteView.value === "commands" ||
			(!!slash.value && !slashDismissed.value && (!slashMidMessage.value || matches.value.length > 0))),
)
const menuItems = computed(() => (menuOpen.value ? matches.value : []))
// any list over the box: its text is the list's search
const listOpen = computed(() => menuOpen.value || subPage.value || mentionActive.value)

// An IME's Enter picks a candidate and its Escape drops one; Safari sends the closing key
// after compositionend, marked only by keyCode 229.
const composing = (e) => e.isComposing || e.keyCode === 229

function onKey(e) {
	if (composing(e)) return
	const searching = subPage.value && subSearch.value
	// a phone's return key starts a new line, as in its other chat apps; the send button sends
	if (e.key === "Enter" && !e.shiftKey && !layout.phone) {
		e.preventDefault()
		// a sub-page's search is never a message, even when no row answers it
		// a compaction takes no steering
		if (!searching && !e.repeat) {
			submit((e.metaKey || e.ctrlKey) && !compacting.value ? "steer" : "queue")
		}
	}
	// Backspace on a sub-page's bare "/" goes back a page, as its back arrow does
	if (e.key === "Backspace" && searching && text.value === "/" && box.value?.selectionStart === 1) {
		e.preventDefault()
		const back = stack.value?.querySelector(".flow-palette-panel [data-palette-back]")
		if (back) back.click()
		else openCommands()
	}
	// Escape only closes what is open over the box, and then goes no further: a host's drawer or
	// page under it closes on the next one. With nothing open the key is the host's
	if (e.key === "Escape" && (listOpen.value || modeMenu.value)) {
		e.stopPropagation()
		closePalettes()
		modeMenu.value = false
		mentionDismissed.value = true
	}
}

function pick(command) {
	// a skill goes into the message
	if (command.skill) {
		paletteView.value = null
		replaceSlash(`/${command.name} `)
		return
	}
	// stacked commands swap to their sub-page (run assigns it); the rest close. A "/word" that
	// is all the box holds leaves a bare "/" for the page to search from; a draft around it stays
	const [start, end] = slashRange()
	const alone = !!slash.value && !text.value.slice(0, start).trim() && !text.value.slice(end).trim()
	subSearch.value = !!command.stacked && alone
	if (!command.stacked) paletteView.value = null
	if (subSearch.value) prefill("/", giveFocusBack)
	else if (slash.value) replaceSlash("")
	if (command.stacked) return command.run()
	// after the box takes the focus back, so a command that opens a dialog keeps it there
	nextTick(() => command.run())
}

// the whole "/word" at the caret (like pickMention), or just the caret when the
// list was reopened from a sub-page
function slashRange() {
	const s = slash.value
	if (!s) return [caretPos.value, caretPos.value]
	const queryEnd = s.start + 1 + s.query.length
	return [s.start, queryEnd + text.value.slice(queryEnd).match(/^\S*/)[0].length]
}

// put `value` in that range as a word of its own, taking the space after it
function replaceSlash(value) {
	const [start, end] = slashRange()
	const before = text.value.slice(0, start)
	const head = before + (value && /\S$/.test(before) ? " " : "") + value
	text.value = head + text.value.slice(end).replace(/^ /, "")
	caretPos.value = head.length
	nextTick(() => {
		value ? focusBox() : giveFocusBack()
		if (!rounded.value || boxHasFocus()) box.value?.setSelectionRange(head.length, head.length)
	})
}

const asSent = (value, quoted, refs) =>
	[value, quoted.map(quoteBlock).join("\n\n"), refs.map(refToken).join("\n")].filter(Boolean).join("\n\n")

// `mode` is how it joins a turn that goes; with none going it is just sent
async function submit(mode) {
	if (submitting.value) return
	const during = working.value ? mode : undefined
	const draftText = text.value
	const value = draftText.trim()
	if (!value && !attachments.value.length && !codeRefs.value.length && !quotes.value.length) return
	if (lift.value) {
		gliding.value = true
		setTimeout(() => (gliding.value = false), 450)
	}
	if (value.startsWith("/")) {
		const [name, ...rest] = value.slice(1).split(" ")
		const command = enabledCommands.value.find((c) => c.name === name)
		if (command) {
			text.value = ""
			giveFocusBack() // before it runs, so a command that opens a dialog keeps the focus there
			command.run(rest.join(" ").trim())
			return
		}
	}
	if (needsCwd.value) return // the composer banner points at the fix
	// quotes travel as blockquotes under the message, code references as file:line tokens after them
	const selectedQuotes = [...quotes.value]
	const selectedCodeRefs = [...codeRefs.value]
	const outgoing = asSent(ComposerInput ? draftText : value, selectedQuotes, selectedCodeRefs)
	const selectedAttachments = [...attachments.value]
	const sendingSessionId = flow.state.sessionId
	const mine = ++submissions
	submitting.value = true
	locked.value = true
	try {
		const pending = selectedAttachments.map((item) => preparations.get(item.key)).filter(Boolean)
		if (pending.length) await Promise.all(pending)
		if (flow.state.sessionId !== sendingSessionId) return
		if (selectedAttachments.some((item) => item.error || !attachments.value.includes(item))) return
		// the box and its chips empty as the bubble appears; a send that never lands hands
		// them back rather than losing them. Only what went out: a ref or quote added
		// meanwhile stays staged.
		// words that came in ahead of these while files went up, such as a Stop's, stay
		if (draftText && text.value.endsWith(draftText)) {
			const before = text.value.slice(0, text.value.length - draftText.length)
			text.value = ComposerInput ? before.replace(/\n\n$/, "") : before.trimEnd()
		}
		attachments.value = attachments.value.filter((item) => !selectedAttachments.includes(item))
		flow.clearCodeRefs(selectedCodeRefs)
		flow.clearQuotes(selectedQuotes)
		unlock() // the next message can be typed while this one goes out
		// and sent: the box is empty, so a second Enter cannot send these words twice, and one that waits on a slow start would be lost.
		// A chat that has no session yet is made by this send: the next waits for it, so that the two reach the server in order
		if (flow.state.sessionId) submitting.value = false
		if (await flow.send(outgoing, selectedAttachments, during, !!ComposerInput)) {
			for (const item of selectedAttachments) revokePreview(item)
		} else {
			text.value = text.value ? `${draftText}\n\n${text.value}` : draftText // ahead of anything typed meanwhile
			attachments.value = [...selectedAttachments, ...attachments.value]
			comesBack(selectedCodeRefs, selectedQuotes)
		}
	} finally {
		if (mine === submissions) submitting.value = false
		unlock()
	}
}

function unlock() {
	if (!locked.value) return
	locked.value = false
	// re-enabling the disabled textarea does not restore focus on its own
	nextTick(giveFocusBack)
}

// rewinds prefill via the store's draft channel (also fed by per-bubble rewind)
async function rewind() {
	await flow.rewindLastUserMessage()
}

watch(
	() => flow.state.draft,
	(draft) => {
		if (draft == null) return
		// In a Markdown editor a final blockquote or @path:line can be literal text.
		const source = typeof draft === "string" ? draft : draft.text ?? ""
		const { body, refs } = ComposerInput ? { body: source, refs: [] } : splitCodeRefs(source)
		const { body: plain, quotes: quoted } = ComposerInput ? { body, quotes: [] } : splitQuotes(body)
		text.value = draft.keep ? [plain, text.value].filter(Boolean).join("\n\n") : plain
		caretPos.value = text.value.length
		if (!draft.keep) {
			flow.clearCodeRefs()
			flow.clearQuotes()
		}
		comesBack(refs, quoted)
		if (!draft.keep) clearAttachments()
		const restored = (typeof draft === "string" ? [] : draft.attachments ?? []).map((item) => ({
			...item,
			key: `stored:${item.id}`,
		}))
		attachments.value = draft.keep ? [...restored, ...attachments.value] : restored
		const sessionId = flow.state.sessionId
		const generation = previewGeneration
		if (sessionId) void loadStoredPreviews(restored, sessionId, generation)
		flow.setDraft(null)
		nextTick(draft.keep ? giveFocusBack : focusBox) // a Stop's words come back unasked, a rewound message is there to be changed
	},
)

async function cwdCommand(arg) {
	const cwd = arg || (await flow.pickFolder()) // no arg: the daemon's native folder dialog
	if (!cwd) return
	flow.startNewChat({ cwd }) // the session itself is created on the first message
}

// a waiting message's button steers it into the turn going; a host ends a turn that waits on a card instead
const endsTheTurn = computed(() => !!flow.options?.queue && !!flow.state.conversation.pendingApproval)
const sendLabel = computed(() => (endsTheTurn.value ? __("Send now") : running.value ? __("Steer") : __("Send")))
const sendTitle = computed(() =>
	endsTheTurn.value
		? __("End the turn going and send it")
		: running.value
			? __("Add it to the running turn")
			: __("Send it now")
)

// a queued message is changed where it stands, until the turn takes it
const editing = ref(null)
const editText = ref("")
const queueEditor = ref(null)
let editFrom = ""
const unfolded = ref(null) // the row showing all its words
function pressWords(item, event) {
	const words = event.currentTarget
	const cut = item.label.includes("\n") || words.scrollWidth > words.clientWidth
	if (cut && unfolded.value !== item.key) return void (unfolded.value = item.key)
	if (item.steering) unfolded.value = null
	else if (!props.disabled && !item.pending) editQueued(item)
}
function editQueued(item) {
	unfolded.value = null
	editing.value = item.key
	editText.value = editFrom = item.message
	nextTick(() => [].concat(queueEditor.value ?? [])[0]?.focus())
}
// the turn took it while it was being changed: the change is not lost, it waits in the box
watch(
	() => flow.state.queued.filter((item) => !item.steering).map((item) => item.key),
	(keys) => {
		if (editing.value == null || keys.includes(editing.value)) return
		const changed = ComposerInput ? editText.value : editText.value.trim()
		editing.value = null
		if (!changed.trim() || changed === editFrom) return
		text.value = text.value ? `${text.value}\n\n${changed}` : changed
		flow.notify(__("It had gone in already. Your change is in the box."))
		nextTick(() => box.value?.focus())
	},
)
async function saveQueued(item, focus = focusBox) {
	if (editing.value !== item.key) return
	editing.value = null
	await flow.changeQueued(item, editText.value, !!ComposerInput)
	focus()
}

// the queue's buttons hand the cursor back to the box
function steerQueued(item) {
	flow.sendQueued(item)
	giveFocusBack()
}

function dropQueued(item) {
	flow.removeQueued(item)
	giveFocusBack()
}

// the menu gives the keyboard back to its button, as the model button's does
function closeModeMenu() {
	modeMenu.value = false
	nextTick(() => modeButton.value?.focus())
}

function chooseMode(mode) {
	closeModeMenu()
	flow.setMode(mode)
}

function prefill(value, focus = focusBox) {
	text.value = value
	caretPos.value = value.length
	nextTick(focus)
}

function addFiles(files) {
	addLocalFiles(files)
	nextTick(giveFocusBack)
}

defineExpose({ text, prefill: (value) => prefill(value), addFiles, canAttach: () => !locked.value && !props.disabled })
</script>
