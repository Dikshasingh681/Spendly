// main.js — site-wide JavaScript

// Ask before submitting any form marked with data-confirm="...".
// Used by the Delete buttons on the profile page (Step 9). Cancelling
// the dialog stops the submit, so nothing is sent to the server.
document.addEventListener("submit", function (event) {
    var form = event.target;
    var message = form.getAttribute && form.getAttribute("data-confirm");
    if (message && !window.confirm(message)) {
        event.preventDefault();
    }
});
