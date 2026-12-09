<script setup>
// A Frappe site's connection as the real form asks it (data_source/source_form.vue's fields, in
// frappe-ui's FormControl and Password), for the tenth round's pages: empty for a new source,
// filled for one that is saved, with the password's refusal under it when the site said no.
import { reactive, ref } from "vue";
import { ErrorMessage, FormControl, Password } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import { SITES } from "./sample10.js";

const props = defineProps({
	filled: { type: Boolean, default: false },
	refused: { type: Boolean, default: false },
	// user and password one under the other, for a narrow card or pane
	narrow: { type: Boolean, default: false },
});
const site = SITES.erp;
const s = reactive(
	props.filled
		? {
				type: "MariaDB",
				host: site.host,
				port: "3306",
				database: "fernhill_erp",
				user: "reader",
		  }
		: { type: "MariaDB", host: "", port: "", database: "", user: "" }
);
const password = ref("");
const TYPES = ["MariaDB", "Postgres"];
</script>

<template>
	<!-- the order a person fills it in: what, where, then who -->
	<div class="flex flex-col gap-4" :class="narrow ? '' : 'max-w-lg'" data-connect10>
		<FormControl
			v-model="s.type"
			type="select"
			:label="__('Database type')"
			:options="TYPES"
		/>
		<FormControl v-model="s.host" :label="__('Host')" placeholder="erp.example.com" required />
		<div class="grid grid-cols-[6rem_1fr] gap-3">
			<FormControl v-model="s.port" :label="__('Port')" placeholder="3306" />
			<FormControl v-model="s.database" :label="__('Database')" required />
		</div>
		<div class="grid gap-3" :class="narrow ? 'grid-cols-1' : 'grid-cols-2'">
			<FormControl v-model="s.user" :label="__('User')" required autocomplete="off" />
			<div class="flex flex-col gap-1.5">
				<Password
					v-model="password"
					:label="__('Password')"
					required
					autocomplete="new-password"
					data-password
				/>
				<ErrorMessage v-if="refused" :message="__('The site refused this password')" />
			</div>
		</div>
	</div>
</template>
