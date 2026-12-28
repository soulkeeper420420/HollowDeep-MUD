export function validCharacterLogin(username, password) {
  return typeof username === 'string' && /^[A-Za-z]{3,19}$/.test(username) &&
    typeof password === 'string' && /^[ -~]{3,14}$/.test(password);
}

// Only send credentials in response to Mordor's initial login prompts. The
// bridge sends Telnet echo changes in order with the game output.
/**
 * @param {{username: string, password: string}} credentials
 * @param {(reply: string) => void} send
 */
export function startCharacterLogin({ username, password }, send) {
  if (!validCharacterLogin(username, password)) throw new Error('Use your Mordor character name and password.');
  let step = 'name';
  let hidden = false;
  let pending = '';
  let secret = password;
  password = '';

  function cancel() {
    step = 'done';
    pending = '';
    secret = '';
  }

  return {
    cancel,
    receive(message) {
      if (step === 'done') return;
      if (message.type === 'echo') hidden = message.enabled === false;
      if (message.type === 'output' && typeof message.data === 'string') {
        pending = (pending + message.data).slice(-256);
      }
      if (step === 'name' && !hidden && pending.endsWith('Please enter name: ')) {
        step = 'password';
        pending = '';
        send(username);
      } else if (step === 'password' && hidden && pending.endsWith('Please enter password: ')) {
        const reply = secret;
        cancel();
        send(reply);
      } else if (step === 'password' && pending.endsWith('Did I get that right? ')) {
        // Mordor offers creation when a name is unknown. Let the player decide.
        cancel();
      }
    },
  };
}

// Website account pairing codes are one-time credentials. Do not place the
// command in terminal transcripts, history, maps or exported adventure logs.
export function isWebsitePairCommand(command) {
  return typeof command === 'string' && /^\s*webl(?:i(?:n(?:k)?)?)?(?:\s|$)/i.test(command);
}
