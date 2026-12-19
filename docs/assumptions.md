# Assumptions and source checks

## Hangar triangle count

The Environment page states that the hangar mesh has 35,794 triangles. The
official `data/official/Hangar_model.stl` file has 34,156 triangles when its
binary STL header is read directly. The submission should note this mismatch.
The simulator will use the official STL file as the source of truth, not the
count stated on the page.

## Sample aircraft

The Boeing 787-10 file is approximate geometry supplied by the organizers for
development. It is not a source of test-object geometry. The submitted
autonomy code must never read it at test time.

## Source files

The official hangar, sample aircraft, sample point cloud, and sample BOM were
downloaded through the participant gate on 2026-12-18. Participant credentials
and session tokens are not stored in the repository.
