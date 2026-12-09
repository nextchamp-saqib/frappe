<script setup>
// Who reads the Datasets: roles, ticked. Until one is, only a System Manager reads them.
import { Checkbox } from "frappe-ui";
import { translate as __ } from "@framework/ui/utils";

import { ROLES } from "./sample10.js";

const model = defineModel({ type: Array, default: () => [] });
const flip = (r) =>
	(model.value = model.value.includes(r)
		? model.value.filter((x) => x !== r)
		: [...model.value, r]);
</script>

<template>
	<div class="flex flex-col gap-1" data-readers10>
		<Checkbox
			v-for="r in ROLES"
			:key="r"
			:label="r"
			padded
			:model-value="model.includes(r)"
			@update:model-value="flip(r)"
		/>
	</div>
</template>
