export const doseUnits = ['tablet', 'capsule', 'mg', 'g', 'mcg', 'mL', 'L', 'unit', 'IU', 'drop', 'puff', 'patch', 'sachet'];
export const istToday = () => {
  const parts = new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Kolkata', year: 'numeric', month: '2-digit', day: '2-digit' }).formatToParts(new Date());
  const value = (type: string) => parts.find(part => part.type === type)?.value;
  return `${value('year')}-${value('month')}-${value('day')}`;
};
