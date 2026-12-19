import Std

/- The database retains one row per message. Compare the whole observation,
   in the same order as the SQL tuple (total tokens, output tokens, ISO day).
   Day numbers stand for the chronological order of ISO dates. -/
@[ext] structure Reading where
  tokens : Nat
  output : Nat
  day : Nat

def earlier (a b : Reading) : Prop :=
  a.tokens < b.tokens ∨ (a.tokens = b.tokens ∧
  (a.output < b.output ∨ (a.output = b.output ∧ a.day < b.day)))

instance (a b : Reading) : Decidable (earlier a b) := by
  unfold earlier
  infer_instance

def keep (a b : Reading) : Reading := if earlier a b then b else a

theorem repeatSafe (a : Reading) : keep a a = a := by
  unfold keep
  split <;> rfl

theorem orderIndependent (a b : Reading) : keep a b = keep b a := by
  unfold keep earlier
  repeat' split
  all_goals first | rfl | (apply Reading.ext <;> omega)

theorem groupIndependent (a b c : Reading) :
    keep (keep a b) c = keep a (keep b c) := by
  unfold keep earlier
  repeat' split
  all_goals first | rfl | (apply Reading.ext <;> omega)

theorem preservesPeak (a b : Reading) :
    (keep a b).tokens = max a.tokens b.tokens := by
  unfold keep earlier
  split <;> omega

theorem replaySafe (prior : Reading) (batch : List Reading) :
    (batch ++ batch).foldl keep prior = batch.foldl keep prior := by
  have fold (x a : Reading) (xs : List Reading) :
      xs.foldl keep (keep x a) = keep x (xs.foldl keep a) := by
    induction xs generalizing a with
    | nil => rfl
    | cons h t ih => simp only [List.foldl_cons, groupIndependent, ih]
  let result := batch.foldl keep prior
  have absorbed : keep result prior = result := by
    rw [orderIndependent]
    unfold result
    rw [← fold, repeatSafe]
  rw [List.foldl_append]
  change batch.foldl keep result = result
  calc
    _ = batch.foldl keep (keep result prior) := by rw [absorbed]
    _ = keep result result := fold result prior batch
    _ = result := repeatSafe result

-- Emit the result of the same definition for the offline database test.
def main : IO Unit := do
  let mut rows : Array Reading := #[]
  for t in [0:4] do
    for o in [0:4] do
      for d in [1:4] do
        rows := rows.push ⟨t, o, d⟩
  for a in rows do
    for b in rows do
      let r := keep a b
      IO.println s!"{a.tokens} {a.output} {a.day} {b.tokens} {b.output} {b.day} {r.tokens} {r.output} {r.day}"
