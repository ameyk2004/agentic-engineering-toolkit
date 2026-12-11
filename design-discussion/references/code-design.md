# Code design (Step 4)

The aim is code that lands in the right place, reuses what already exists, and changes no more
than it needs to. Teach the *why* behind each choice.

## 1. Map the layers

Read the code and name the layers it really has. For example:

```
API handler → service → data access (repository/model) → helpers/utils + config
```

Other shapes are common: controller → use case → gateway, or a component → hook → API client.
Show the map, and mark each file the feature touches as **New**, **Extend** or **Reuse**. Fade
the files it leaves alone.

## 2. Offer the two paths

Ask *"Code layout?"* with the options *I'll propose where code goes* and *Recommend options*.
Then check every planned change against these five questions:

1. **Right place?** Does the code sit in the layer and file whose job it matches? Watch for HTTP
   details leaking into services, business rules in handlers, and queries outside the data
   layer.
2. **Existing helper?** Search the repo for similar names and patterns (grep) before accepting a
   new helper. Reuse it if it fits, extend it if it nearly fits, and create a new one only when
   it doesn't. Name what you searched for.
3. **Generalise or keep it specific?** Generalise when it costs little now *and* a second use is
   real or planned. Keep it specific when generalising would mean guessing at future needs.
   Write down which you chose and why.
4. **Smallest change with the right shape?** Don't refactor working code unless the feature
   needs it. If it does, make the refactor its own commit in the build plan.
5. **Testable?** Each new piece should be testable without mocking half the system. If a test
   is hard to write, the design usually needs to change.

Watch for three habits AI-written code tends toward:
- **Bolting new code onto the nearest function**, when the logic belongs elsewhere
- **Duplicating a helper that already exists**
- **Adding abstractions nobody needs yet**

## 3. Write the code design section

Fill in these parts, in this order:

1. **Layer map**, with each touched file marked New, Extend or Reuse
2. **Call chain for each flow**, function by function
3. **Interfaces:** signatures with a one-line purpose each, in the repo's language. Give
   signatures only, never the function bodies.
4. **Data model changes:** columns, types, keys and indexes, and changes to existing tables
5. **Errors:** each error, where it is raised, and what the user sees
6. **Reuse, generalise, or leave alone:** three short lists with the reasoning. This is the teaching
   part.
7. **One line on what is not touched**, plus any change to existing behaviour
