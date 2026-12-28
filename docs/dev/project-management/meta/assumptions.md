## 1: Make the waypoint frontend package with the page frame and the style base

- tsconfig.json is an exact copy of the one of postup.
- width 100% is for text fields: input except checkbox and radio, and textarea; not select.
- Values that the design leaves open: focus outline 3px with 2px offset; the filled button has no border, radius 0.5rem, padding 0.5rem 1rem.

## 2: Write the API client lib/api.ts

- A failed envelope without a reason gets the text of rule 4 with the status, also for status 200.
- A 2xx answer to an action that is JSON but no envelope, and a 204, get the text of rule 6.
- When goto rejects during the way to the login page, its error goes to the caller unchanged.
- The address is read when the 401 arrives, not when the request starts.

## 3: Write PageHeader, Busy, the session check in the layout, the error page and the login page

- The guard against a second session check is inside check(), so it also covers Try again.
- The place line is aligned to the right, so its position is the same with and without the Back control.
- The error page sets no title, because the design names none.
- Spacing, font sizes and the border of the field are the choice of the implementor.
- The old connection error may stay on the screen while the check of a new path runs; the page itself stays hidden.

## 4: Write the tap rule lib/touch-targets.ts

- Markup that does not parse makes tapFaults throw.
- A constant text in an expression, class={'tap'}, is a fault like class={x}.
- The match of type="hidden" is exact and case-sensitive.
- A component such as <Button> is no control; its own file is checked.

## 5: Wire the waypoint frontend into the wheel and the CI

- The CI matrix and the frontends of the build hook must be the same set of folders.
- The frontend job of the CI has no continue-on-error, not even with the value false.

## 6: Write the web manifest and the icon generator, and make the three icons

- An unknown argument of the icon script ends with an error, so a mistyped --check never writes the icons.
- The icons hold only the header, the image data and the end chunk; one more chunk counts as a difference.
- The whole mark stays inside the circle of 80 percent of the width, because a phone can cut the icon to that circle.
- The icon script does not make the static folder; the folder belongs to the checkout.

## 7: Write the layout test in WebKit and run it in the CI

- Each entry of CASES also gives the exact number of visible controls, so a page that lost its controls does not pass.
- The preview server makes its own page with the policy in a header, so the policy test gives the browser the file build/index.html.
- checkLayout also reports content outside the screen, controls that a tap does not reach, and fields with text below 16 px; later pages get these checks too.
- The padding of the page is exactly the inset of the phone when that is larger than 1rem.
- The new test files are not type-checked in the CI: the types of Node are not a dependency of the frontend.

## 8: Write the documents: architecture, tool page, agent guide and changelog

- The steps for Safari (Share, Add to Home Screen, Add) and the second login in the home screen app are the known behaviour of the iPhone; nobody tried them on a device.
- The document tells a developer to use Node.js 26, the version of the CI, because the test tools refuse some versions that the build accepts.
