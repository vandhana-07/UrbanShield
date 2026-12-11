const RESOURCES = ["crews", "pumps", "budget"];

export function resolveStaticReplay(snapshot, request) {
  const limits = Object.fromEntries(RESOURCES.map((resource) => [resource, request[resource]]));
  const caps = RESOURCES.map((resource) => limits[resource]);
  const tight = [0, 0, 0];
  for (const totals of snapshot.resource_states) {
    if (totals.every((value, axis) => value <= caps[axis])) {
      totals.forEach((value, axis) => { tight[axis] = Math.max(tight[axis], value); });
    }
  }

  const allocations = snapshot.allocations[tight.join(":")];
  if (!allocations) throw new Error("These resource limits could not be matched to a replay.");
  const radius = request.radius_m;
  const locations = snapshot.locations.map((site) => ({
    ...site,
    matches_reference: site.in_mapped_extent || (radius > 0 && site.extent_distance_m <= radius),
  }));
  const referenceSites = locations.filter((site) => site.matches_reference);

  const plans = Object.fromEntries(Object.entries(allocations).map(([key, plan]) => {
    const assignedReference = referenceSites.filter((site) => plan.assignments[site.zone_id]);
    const residents = assignedReference.reduce((sum, site) => sum + Math.round(site.nearby_population * 100), 0);
    return [key, {
      ...plan,
      reference_sites_assigned: assignedReference.length,
      reference_sites_total: referenceSites.length,
      nearby_residents_at_reference_sites: residents / 100,
    }];
  }));

  return {
    event: snapshot.event,
    population: snapshot.population,
    limits,
    reference_radius_m: radius,
    locations,
    plans,
  };
}

export async function fetchReplay(eventId, request, signal) {
  if (import.meta.env.MODE === "pages") {
    const response = await fetch(`${import.meta.env.BASE_URL}replays/${eventId}.json`, { signal });
    if (!response.ok) throw new Error("The replay snapshot could not be loaded.");
    return resolveStaticReplay(await response.json(), request);
  }

  const response = await fetch(`/api/replays/${eventId}?${new URLSearchParams(request)}`, { signal });
  const payload = await response.json();
  if (!response.ok || !payload.success) throw new Error(payload.error?.message || "The replay could not be loaded.");
  return payload.data;
}
