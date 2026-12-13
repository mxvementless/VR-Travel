(() => {
  const indicator = document.querySelector("[data-booking-status]");
  let attempts = 0;
  async function checkStatus() {
    try {
      const response = await fetch(indicator.dataset.bookingStatus, { cache: "no-store", redirect: "error" });
      if (response.ok) {
        const { status } = await response.json();
        if (status !== "PENDING") {
          location.reload();
          return;
        }
      }
    } catch {
      // A temporary connection failure is retried on the next poll.
    }
    if (++attempts < 40) setTimeout(checkStatus, 3000);
  }
  setTimeout(checkStatus, 1500);
})();
